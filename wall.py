"""The photo wall: students share a photo and/or a thank-you note. Staff approve each post first.
Everything can be downloaded as images (PNG), so nothing is lost when the pilot ends."""
import base64
import io
import textwrap
import uuid
import zipfile

import pandas as pd
import streamlit as st
from PIL import Image, ImageDraw, ImageFont, ImageOps

import content as C
import storage
from common import blocked, esc, html, is_preview, label, my_email, nice_date, now_iso, parse_date, today, track

CHUNK = 45_000          # characters per Sheet cell (limit is 50,000)
MAX_CHARS = CHUNK * 3   # three cells per photo, about 100 KB of JPEG
NOTE_COLOURS = ["#FFF0B3", "#DCEBFC", "#FCDDE3", "#DDF3E5"]
INK = "#1E2B45"
INK_SOFT = "#56617A"


# ---------------- photos ----------------
def compress(uploaded):
    """Turn an uploaded photo into a small JPEG, as text that fits in three Sheet cells."""
    img = Image.open(uploaded)
    img = ImageOps.exif_transpose(img).convert("RGB")
    for side, quality in [(1100, 72), (1000, 65), (900, 60), (800, 55), (700, 50), (600, 45), (500, 40)]:
        im = img.copy()
        im.thumbnail((side, side))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=quality, optimize=True)
        text = base64.b64encode(buf.getvalue()).decode()
        if len(text) <= MAX_CHARS:
            return text
    return None


def photo_text(post):
    return (post.get("photo_a") or "") + (post.get("photo_b") or "") + (post.get("photo_c") or "")


def photo_bytes(post):
    text = photo_text(post)
    return base64.b64decode(text) if text else None


# ---------------- posts ----------------
def all_posts():
    try:
        df = storage.read("notes")
    except Exception:
        df = pd.DataFrame(columns=storage.TABLES["notes"])
    df = df.copy()
    df["note_id"] = [nid or f"row{k}" for k, nid in enumerate(df["note_id"])]
    return df


def delete_post(note_id):
    storage.delete_rows("notes", "note_id", note_id)


def delete_button(post, key, label="Delete"):
    """A delete button that asks 'Are you sure?' first. Returns True once the post is deleted."""
    ss = st.session_state
    nid = post["note_id"]
    if ss.get("confirm_delete") == nid:
        st.warning("Delete this post for good? This can't be undone.")
        a, b = st.columns(2)
        if a.button("Yes, delete", key=f"yes_{key}", type="primary"):
            if blocked():
                return False
            try:
                delete_post(nid)
            except Exception:
                st.error("It couldn't be deleted just now. Please try again in a minute.")
                return False
            ss.confirm_delete = None
            return True
        if b.button("Cancel", key=f"no_{key}"):
            ss.confirm_delete = None
            st.rerun()
    elif st.button(label, key=f"del_{key}", icon=":material/delete:", type="tertiary"):
        ss.confirm_delete = nid
        st.rerun()
    return False


def approved_posts():
    df = all_posts()
    return df[df["approved"].str.lower() == "yes"].iloc[::-1].to_dict("records")


# ---------------- PNG downloads ----------------
def _font(size):
    return ImageFont.load_default(size=size)


def _wrap(draw, text, font, width):
    lines = []
    for para in str(text).splitlines() or [""]:
        words, line = para.split(), ""
        for w in words:
            trial = (line + " " + w).strip()
            if draw.textlength(trial, font=font) <= width:
                line = trial
            else:
                if line:
                    lines.append(line)
                while draw.textlength(w, font=font) > width and len(w) > 1:  # very long word
                    cut = max(1, int(len(w) * width / draw.textlength(w, font=font)) - 1)
                    lines.append(w[:cut])
                    w = w[cut:]
                line = w
        lines.append(line)
    return lines


def card_image(post, width=700, colour=None):
    """One post drawn as a card: photo on top, note below, like a polaroid."""
    colour = colour or NOTE_COLOURS[hash(post.get("note_id", "")) % len(NOTE_COLOURS)]
    pad = 32
    inner = width - pad * 2
    f_to, f_body, f_from = _font(30), _font(24), _font(20)
    measure = ImageDraw.Draw(Image.new("RGB", (10, 10)))

    photo = None
    raw = photo_bytes(post)
    if raw:
        try:
            photo = Image.open(io.BytesIO(raw)).convert("RGB")
            photo.thumbnail((inner, inner * 1.3))
        except Exception:
            photo = None

    to = f"To {post['to']}," if post.get("to") else ""
    body_lines = _wrap(measure, post.get("message", ""), f_body, inner)
    frm = f"– {post['from']}" if post.get("from") else ""
    h = pad
    if photo:
        h += photo.height + 24
    if to:
        h += 44
    h += len(body_lines) * 34
    if frm:
        h += 40
    h += pad

    img = Image.new("RGB", (width, h), colour)
    d = ImageDraw.Draw(img)
    y = pad
    if photo:
        img.paste(photo, (pad + (inner - photo.width) // 2, y))
        y += photo.height + 24
    if to:
        d.text((pad, y), to, font=f_to, fill=INK)
        y += 44
    for line in body_lines:
        d.text((pad, y), line, font=f_body, fill=INK)
        y += 34
    if frm:
        y += 6
        d.text((width - pad - d.textlength(frm, font=f_from), y), frm, font=f_from, fill=INK_SOFT)
    return img


def wall_image(posts):
    """The whole wall as one tall image, two cards per row."""
    col_w, gap, margin = 560, 28, 40
    width = margin * 2 + col_w * 2 + gap
    cards = [card_image(p, col_w, NOTE_COLOURS[k % len(NOTE_COLOURS)]) for k, p in enumerate(posts)]
    header = 120
    heights = [0, 0]
    places = []
    for c in cards:  # put each card in the shorter column
        col = 0 if heights[0] <= heights[1] else 1
        places.append((col, heights[col]))
        heights[col] += c.height + gap
    total_h = header + max(heights + [0]) + margin
    img = Image.new("RGB", (width, total_h), "#EEF2F6")
    d = ImageDraw.Draw(img)
    d.text((margin, 34), f"{C.SITE_NAME} · Photo wall", font=_font(40), fill=INK)
    d.text((margin, 84), f"{len(posts)} post{'s' if len(posts) != 1 else ''} · saved {nice_date(today())}", font=_font(22), fill=INK_SOFT)
    for c, (col, y) in zip(cards, places):
        img.paste(c, (margin + col * (col_w + gap), header + y))
    return img


def png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def zip_of_posts(posts):
    """Every post as its own PNG, plus the whole wall and a spreadsheet, in one zip."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for k, p in enumerate(posts, 1):
            z.writestr(f"post_{k:03d}.png", png(card_image(p)))
        if posts:
            z.writestr("whole_wall.png", png(wall_image(posts)))
        cols = ["created_at", "to", "message", "from", "approved", "email"]
        z.writestr("posts.csv", pd.DataFrame(posts).reindex(columns=cols).to_csv(index=False))
    return buf.getvalue()


@st.cache_data(ttl=600, show_spinner="Getting the wall ready…")
def wall_png(note_ids):
    """Cached by the list of posts, so the image is only redrawn when the wall changes."""
    posts = [p for p in approved_posts() if p["note_id"] in set(note_ids)]
    return png(wall_image(posts))


# ---------------- page ----------------
def page():
    html("""<h1 class="hs-h1">Photo wall</h1>
    <p class="hs-lede" style="margin-bottom:1rem">Share a photo, or say thanks to someone who helped you settle in:
    hostel staff, a Teacher Mentor, a senior or a friend.</p>""")
    html("""<div class="wall-rules"><b>Keep it kind and appropriate.</b> Anything inappropriate will be taken down.</div>""")

    ss = st.session_state
    with st.container(key="card_noteform"):
        if ss.get("note_sent"):
            st.success("Thank you! Your post will appear on the wall once a staff member has checked it.")
            if st.button("Share something else"):
                ss.note_sent = False
                st.rerun()
        else:
            with st.form("note_form", clear_on_submit=True, border=False):
                photo = st.file_uploader("Add a photo (optional)", type=["jpg", "jpeg", "png", "webp"])
                ok_photo = st.checkbox("Everyone in this photo is happy for it to be shared on this site.")
                msg = st.text_area("Your message", placeholder="Thank you for… / Our first hawker dinner!", max_chars=300)
                to = st.text_input("Who is it for? (optional)", placeholder="e.g. My roommate", max_chars=60)
                frm = st.text_input("From (optional)", placeholder="e.g. a new JC1 student", max_chars=40,
                                    help="Please don't write your full name.")
                sent = st.form_submit_button("Post to the wall")
            if sent:
                if not msg.strip() and photo is None:
                    st.error("Add a photo or a message, then post.")
                elif photo is not None and not ok_photo:
                    st.error("Please tick the box to confirm everyone in the photo is happy for it to be shared.")
                elif not blocked():
                    text = ""
                    if photo is not None:
                        try:
                            text = compress(photo) or ""
                        except Exception:
                            text = ""
                        if not text:
                            st.error("That photo couldn't be used. Try a different photo (JPG or PNG).")
                            st.stop()
                    try:
                        storage.append("notes", {
                            "created_at": now_iso(), "to": to.strip(), "message": msg.strip(), "from": frm.strip(),
                            "approved": "no", "email": my_email(), "note_id": uuid.uuid4().hex[:10],
                            "photo_a": text[:CHUNK], "photo_b": text[CHUNK:CHUNK * 2], "photo_c": text[CHUNK * 2:]})
                        track("wall_post", "photo" if text else "note")
                        ss.note_sent = True
                        st.rerun()
                    except Exception:
                        st.error("Your post couldn't be saved just now. Please try again in a minute.")

    me = (my_email() or "").strip().lower()
    mine = all_posts()
    mine = mine[mine["email"].str.strip().str.lower() == me].iloc[::-1].to_dict("records") if me else []
    if mine:
        st.write("")
        with st.expander(f"My posts ({len(mine)})"):
            status = {"yes": "On the wall", "no": "Waiting for approval", "hidden": "Taken down"}
            for p in mine:
                with st.container(border=True):
                    st.caption(status.get(p.get("approved", "").lower(), ""))
                    st.write((p.get("message") or "").strip() or "(photo)")
                    if delete_button(p, f"mine_{p['note_id']}"):
                        st.rerun()

    posts = approved_posts()
    samples = not posts
    st.write("")
    label("On the wall", "samples" if samples else "")
    shown = posts or [{"note_id": f"s{k}", "to": n["to"], "message": n["msg"], "from": n["from"]} for k, n in enumerate(C.SAMPLE_NOTES)]
    cols = st.columns(2, gap="medium")
    for k, p in enumerate(shown):
        with cols[k % 2]:
            with st.container(key=f"post{k % 4}_{k}"):
                raw = photo_bytes(p)
                if raw:
                    st.image(raw, width="stretch")
                to = f'<span class="to">To {esc(p["to"])},</span>' if p.get("to") else ""
                frm = f'<span class="from">– {esc(p["from"])}</span>' if p.get("from") else ""
                html(f'<div class="note-body">{to}{esc(p.get("message", ""))}{frm}</div>')
                if not samples and me and p.get("email", "").strip().lower() == me:
                    if delete_button(p, f"wall_{p['note_id']}", "Delete my post"):
                        st.rerun()

    # downloads
    st.write("")
    with st.container(key="card_download"):
        label("Keep a copy")
        st.caption("This site is a pilot and won't be here forever. Save the wall, or any post, as an image.")
        if not posts:
            st.caption("Downloads will be ready once posts are on the wall.")
            return
        st.download_button("Download the whole wall (PNG)", wall_png(tuple(p["note_id"] for p in posts)), file_name="photo_wall.png",
                           mime="image/png", icon=":material/download:", on_click=lambda: track("download", "wall"))
        names = [f"{k + 1}. " + (f"To {p['to']}: " if p.get("to") else "") + (p.get("message") or "Photo")[:40]
                 for k, p in enumerate(posts)]
        pick = st.selectbox("Or choose one post", range(len(posts)), format_func=lambda i: names[i])
        st.download_button("Download this post (PNG)", png(card_image(posts[pick])), file_name=f"post_{pick + 1}.png",
                           mime="image/png", icon=":material/download:", on_click=lambda: track("download", "post"))
