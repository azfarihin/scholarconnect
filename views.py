"""The student pages. Each function draws one page."""
import uuid

import pandas as pd
import streamlit as st

import auth
import content as C
import nav
import storage
from common import (blocked, check_key, contact_email, device, esc, first_name, for_my_stage, html, is_preview, label,
                    link_html, me, my_email, my_stage, nice_date, now_iso, parse_date, short_date, stage_index,
                    today, track)


# ---------------- state ----------------
def init_state():
    ss = st.session_state
    ss.setdefault("sid", uuid.uuid4().hex[:12])
    ss.setdefault("votes", {})
    ss.setdefault("forms_done", {})
    load_progress()


ALL_ITEMS = [it["id"] for lst in C.CHECKLISTS for it in lst["items"]]


def load_progress():
    """Load this student's saved ticks once per session (or when the previewed student changes)."""
    ss = st.session_state
    who = my_email() or ("preview:" + me().get("name", "") if is_preview() else "")
    if ss.get("progress_loaded") == who:
        return
    ticks = set()
    if my_email():
        try:
            df = storage.read("progress")
            row = df[df["email"] == my_email()]
            ticks = set(row.iloc[0]["ticks"].split(",")) if not row.empty else set()
        except Exception:
            pass
    for i in ALL_ITEMS:
        ss[check_key(i)] = i in ticks
    ss.progress_loaded = who


def save_progress():
    if blocked() or not my_email():
        return
    ticks = ",".join(i for i in ALL_ITEMS if st.session_state.get(check_key(i)))
    try:
        storage.upsert("progress", "email", {"email": my_email(), "ticks": ticks, "updated_at": now_iso()})
        track("tick", ticks)
    except Exception:
        st.toast("Your tick couldn't be saved just now. It will save next time you tick something.")


def stage_checklist():
    """Before arrival: the 'Before you fly' list. After that: 'First weeks'."""
    i, _ = stage_index()
    return C.CHECKLISTS[0] if i == 0 else C.CHECKLISTS[-1]


def events():
    df, sample = storage.content("events", C.DEFAULT_EVENTS)
    out = []
    for r in df.to_dict("records"):
        d = parse_date(r["date"])
        if d and r["title"]:
            out.append({**r, "d": d})
    return sorted(out, key=lambda e: e["d"]), sample


# ---------------- search (top right of every page) ----------------
def _go(target, query=""):
    track("search_open", query)
    kind, where, open_i = target
    if kind == "guide":
        qp = {"ch": where}
        if open_i is not None:
            qp["open"] = str(open_i)
        st.switch_page(nav.PAGES["guide"], query_params=qp)
    else:
        st.switch_page(nav.PAGES[where])


def search_box():
    q = st.text_input("Search", placeholder="Try: SIM card, luggage, stay out…", key="q", label_visibility="collapsed")
    q = q.strip()
    if len(q) < 2:
        st.caption("Type a word, like SIM, hostel or money.")
        return
    if st.session_state.get("_last_q") != q:
        st.session_state._last_q = q
        track("search", q)
    hits = C.keyword_hits(q)
    results, terms = C.search(q, limit=5)
    if not hits and not results:
        st.caption(f'Nothing found for "{q}". Try a shorter word, like "SIM" or "hostel".')
        return
    for k, (lbl, target) in enumerate(hits):
        if st.button(lbl, key=f"kw_{k}", icon=":material/arrow_forward:", width="stretch", type="tertiary"):
            _go(target, q)
    for k, r in enumerate(results):
        target = ("guide", r["ch"], r["open"]) if r.get("ch") else ("page", r["page"], None)
        if st.button(r["head"], key=f"sr_{k}", width="stretch", type="tertiary"):
            _go(target, q)
        html(f'<small class="sr-snip">{esc(r["where"])} · {C.snippet(r["text"], terms, 110)}</small>')


# ---------------- site feedback (button at the bottom right) ----------------
@st.dialog("Feedback on this site")
def site_feedback_dialog():
    st.caption("Tell us how the site looks and works. Your feedback goes to the TAP team at MOE "
               "and helps us decide what to keep.")
    with st.form("site_fb", clear_on_submit=True, border=False):
        rating = st.radio("How easy is this site to use?", [1, 2, 3, 4, 5], index=None, horizontal=True,
                          help="1 = very hard, 5 = very easy")
        found = st.radio("Did you find what you were looking for today?",
                         ["Yes", "Partly", "No", "I was just looking around"], index=None)
        looking = st.text_input("If not, what were you looking for?", max_chars=200)
        msg = st.text_area("Do you have any other feedback on how the site looks or works?", max_chars=600)
        sent = st.form_submit_button("Send feedback")
    if sent:
        if rating is None and found is None and not msg.strip() and not looking.strip():
            st.error("Answer at least one question, then send.")
            return
        if blocked():
            return
        try:
            storage.append("site_feedback", {"submitted_at": now_iso(), "email": my_email(),
                                             "page": st.session_state.get("current_page", ""),
                                             "rating": rating or "", "found": found or "",
                                             "looking_for": looking.strip(), "message": msg.strip(),
                                             "status": "new", "device": device()})
            track("site_feedback", rating or "")
            st.success("Thank you! Your feedback has been sent to the TAP team.")
        except Exception:
            st.error("Your feedback couldn't be sent just now. Please try again in a minute.")


# ---------------- polls ----------------
def poll_counts(poll_id, options):
    try:
        df = storage.read("poll_votes")
    except Exception:
        df = pd.DataFrame(columns=storage.TABLES["poll_votes"])
    df = df[df["poll_id"] == poll_id]
    latest = df.drop_duplicates(subset="session", keep="last") if not df.empty else df
    return [int((latest["option"] == o).sum()) for o in options]


def voter_id():
    return my_email() or st.session_state.sid


def my_vote(poll_id):
    if poll_id in st.session_state.votes:
        return st.session_state.votes[poll_id]
    if is_preview():
        return None
    try:
        df = storage.read("poll_votes")
        mine = df[(df["poll_id"] == poll_id) & (df["session"] == voter_id())]
        return mine.iloc[-1]["option"] if not mine.empty else None
    except Exception:
        return None


def poll(p):
    with st.container(key=f"card_poll_{p['id']}"):
        label("Quick poll")
        html(f"<h3 class='poll-t'>{esc(p['title'])}</h3><p class='poll-q'>{esc(p['q'])}</p>")
        mine = my_vote(p["id"])
        if mine is None:
            cols = st.columns(2)
            for i, o in enumerate(p["opts"]):
                if cols[i % 2].button(o, key=f"vote_{p['id']}_{i}", width="stretch"):
                    if not blocked():
                        try:
                            storage.append("poll_votes", {"voted_at": now_iso(), "poll_id": p["id"], "option": o,
                                                          "session": voter_id()})
                            st.session_state.votes[p["id"]] = o
                            track("vote", f"{p['id']}: {o}")
                        except Exception:
                            st.error("Your vote couldn't be saved just now. Please try again in a minute.")
                        st.rerun()
            st.caption("Tap an option to vote and see the results.")
        else:
            counts = poll_counts(p["id"], p["opts"])
            total = sum(counts) or 1
            rows = "".join(
                f'<div class="bar {"mine" if o == mine else ""}"><i style="width:{round(c / total * 100)}%"></i>'
                f'<span>{esc(o)}{" · your pick" if o == mine else ""}</span><span class="pct">{round(c / total * 100)}%</span></div>'
                for o, c in zip(p["opts"], counts))
            html(f'<div class="bars">{rows}</div>')
            c1, c2 = st.columns([3, 2])
            c1.caption(f"{sum(counts)} vote{'s' if sum(counts) != 1 else ''} so far")
            if c2.button("Change my vote", key=f"revote_{p['id']}"):
                st.session_state.votes[p["id"]] = None
                st.rerun()


# ---------------- pages ----------------
SHOW_EMAILS = False
SHOW_PHOTOS = True


def home():
    init_state()
    i, names = stage_index()
    steps = "".join(f'<div class="hs-step {"done" if k < i else "now" if k == i else ""}"><i></i>{esc(n)}</div>'
                    for k, n in enumerate(names))
    html(f"""<h1 class="hs-h1">Hi{(", " + esc(first_name())) if first_name() and not first_name().startswith("Sample") else " there"}! Welcome to your Singapore journey.</h1>
    <p class="hs-lede">You're in the <b>{esc(names[i])}</b> stage. Here's what to look out for.</p>
    <div class="hs-stepper">{steps}</div>""")

    # nudges: reminders for checklist items not yet ticked
    ndf, n_sample = storage.content("nudges", C.DEFAULT_NUDGES)
    nudges = [n for n in ndf.to_dict("records")
              if n.get("active", "yes").strip().lower() != "no" and for_my_stage(n.get("stages"))
              and not st.session_state.get(check_key(n.get("item_id", "").strip()))]
    if nudges:
        st.write("")
        with st.container(key="nudges"):
            label(f"Things to do now ({len(nudges)})")
            html("".join(f'<div class="nudge"><span class="nudge-i">!</span><span>{esc(n["message"])}</span></div>' for n in nudges))
            st.page_link(nav.PAGES["checklist"], label="Tick them off in my checklist", icon=":material/edit:")

    st.write("")
    evs, ev_sample = events()
    t = today()
    upcoming = [e for e in evs if e["d"] >= t]
    left_col, right_col = st.columns(2, gap="medium")

    with left_col:
        if upcoming:
            n = upcoming[0]
            days = (n["d"] - t).days
            when = "today!" if days == 0 else "tomorrow" if days == 1 else f"in {days} days"
            after = "".join(f'<div><time>{short_date(e["d"])}</time><span>{esc(e["title"])}</span></div>' for e in upcoming[1:3])
            more = link_html(n.get("link"), "Read more")
            with st.container(key="card_next"):
                label("Next up")
                html(f"""<div class="next"><div class="cal"><div class="cal-m">{n['d'].strftime('%b').upper()}</div>
                <div class="cal-d">{n['d'].day}</div><div class="cal-w">{n['d'].strftime('%a')}</div></div>
                <div><h3>{esc(n['title'])}</h3><span class="count">{when}</span>
                <p>{esc(n.get('label') or '')}{' · ' if n.get('label') and more else ''}{more}</p></div></div>
                <div class="after">{after}</div>""")

    with right_col:
        lst = stage_checklist()
        left = [it for it in lst["items"] if not st.session_state.get(check_key(it["id"]))]
        done_n = len(lst["items"]) - len(left)
        with st.container(key="card_todo"):
            label("To do " + ("before you fly" if lst is C.CHECKLISTS[0] else "in your first weeks"))
            if left:
                html('<ul class="todo">' + "".join(f'<li><span>✏️</span><span>{esc(it["t"])}</span></li>' for it in left[:4]) + "</ul>")
            else:
                html('<p class="hs-hand">All done. Well done!</p>')
            html(f'<div class="prog"><i style="width:{round(done_n / len(lst["items"]) * 100)}%"></i></div><span class="prog-txt">{done_n} of {len(lst["items"])} done</span>')
            st.page_link(nav.PAGES["checklist"], label="Open my checklist", icon=":material/edit:")

    # announcements for this student's stage
    df, ann_sample = storage.content("announcements", C.DEFAULT_ANNOUNCEMENTS)
    anns = [a for a in df.to_dict("records") if for_my_stage(a.get("stages"))]
    anns.sort(key=lambda a: a.get("pinned", "").strip().lower() != "yes")
    if anns:
        st.write("")
        label("Announcements")
        cards = ""
        for a in anns:
            pinned = a.get("pinned", "").strip().lower() == "yes"
            go = link_html(a.get("link"), "Go to it")
            cards += (f'<article class="ann {"pinned" if pinned else ""}">{"<span class=stamp>MUST READ</span>" if pinned else ""}'
                      f'<time>{esc(a["date"])}</time><h3>{esc(a["title"])}</h3>{("<p>" + esc(a["body"]) + "</p>") if str(a.get("body") or "").strip() else ""}{go}</article>')
        html(f'<div class="anns">{cards}</div>')

    if evs:
        st.write("")
        label("Your journey at a glance")
        nxt = upcoming[0] if upcoming else None
        items = "".join(f'<li class="{"done" if e["d"] < t else ""} {"is-next" if e is nxt else ""}"><time>{esc(e.get("label") or short_date(e["d"]))}</time><span>{esc(e["title"])}</span></li>' for e in evs)
        html(f'<div class="tl-wrap"><ol class="tl">{items}</ol></div>')

    st.write("")
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        poll(C.POLLS[0])
    with c2:
        if SHOW_PHOTOS:   # placeholder photos hidden until real photos are ready
            label("Life here", "photos coming soon")
            html('<div class="photos">' + "".join(f'<figure class="polaroid"><div class="ph">photo</div><figcaption>{esc(p)}</figcaption></figure>' for p in C.PHOTOS) + "</div>")
        else:
            poll(C.POLLS[1])

    if SHOW_EMAILS:   # hidden for now (Pastoral feedback, Dec 2026); set to True to bring it back
        st.write("")
        label("Emails you may have missed")
        html('<div class="edms">' + "".join(f'<a class="edm" href="{C.route(e["go"])}" target="_self"><b>{esc(e["title"])}</b><small>{esc(e["sub"])}</small></a>' for e in C.EDMS) + "</div>")

    st.write("")
    with st.container(key="teaser_home"):
        html('<div class="teaser"><b>Photo wall</b><p>Share a photo or say thanks to someone who helped you settle in.</p></div>')
        st.page_link(nav.PAGES["thanks"], label="Go to the photo wall", icon=":material/photo_library:")


def guide():
    ids = C.CHAPTER_IDS
    short = {c["id"]: c["short"] for c in C.CHAPTERS}
    ss = st.session_state
    qp = st.query_params.get("ch")
    if qp in ids and ss.get("_ch_from_url") != qp:
        ss.ch_sel = qp
        ss._ch_from_url = qp
    if ss.get("ch_sel") not in ids:
        ss.ch_sel = ss.get("_ch_last", "welcome")
    ss._ch_last = ss.ch_sel

    html("""<h1 class="hs-h1">Information for New Students</h1>
    <p class="hs-lede" style="margin-bottom:1rem">Everything you need before you fly and after you land.</p>""")

    with st.container(key="chtabs"):
        st.pills("Guide sections", ids, format_func=lambda i: short[i], key="ch_sel", label_visibility="collapsed")
    sel = ss.ch_sel or ss._ch_last
    ss._ch_last = sel
    if st.query_params.get("ch") != sel:
        st.query_params["ch"] = sel
        ss._ch_from_url = sel
    if ss.get("_ch_tracked") != sel:
        ss._ch_tracked = sel
        track("guide_section", sel)
    ch = C.CHAPTER_BY_ID[sel]

    open_i = st.query_params.get("open")
    with st.container(key="sheet"):
        body = f"<h2>{esc(ch['title'])}</h2>" + (ch.get("intro") or "")
        if ch.get("sections"):
            secs = "".join(f'<section class="blk">{f"<h3>{s["h"]}</h3>" if s["h"] else ""}{s["html"]}</section>' for s in ch["sections"])
            body += f'<div class="{"cards" if ch.get("layout") == "cards" else ""}">{secs}</div>'
        body += ch.get("outro") or ""
        html(body)
        for k, f in enumerate(ch.get("faqs") or []):
            tag = f"**{f['tag']}** · " if f.get("tag") else ""
            with st.expander(f"{k + 1:02d} · {tag}{f['q']}", expanded=(open_i == str(k))):
                html(f["a"])

    k = ids.index(sel)
    c1, c2 = st.columns(2)

    def go(target):
        st.session_state.ch_sel = target
        st.query_params.pop("open", None)

    if k > 0:
        c1.button(f"← {short[ids[k - 1]]}", on_click=go, args=(ids[k - 1],), width="stretch")
    if k < len(ids) - 1:
        c2.button(f"{short[ids[k + 1]]} →", on_click=go, args=(ids[k + 1],), width="stretch")


def checklist():
    init_state()
    html("""<h1 class="hs-h1">My Checklist</h1>
    <p class="hs-lede">Tick things off as you go.</p>
    <p class="autosave"><span>✓</span> Autosaves: your ticks are saved straight away, so you can come back any time.</p>""")
    lists = C.CHECKLISTS if stage_index()[0] == 0 else list(reversed(C.CHECKLISTS))
    tabs = st.tabs([c["tab"] for c in lists])
    for tab, lst in zip(tabs, lists):
        with tab:
            n = sum(1 for it in lst["items"] if st.session_state.get(check_key(it["id"])))
            total = len(lst["items"])
            with st.container(key=f"book_{lst['id']}"):
                html(f'<div class="book-head"><p class="hs-hand">{esc(lst["hand"])}</p>'
                     f'<div class="prog"><i style="width:{round(n / total * 100)}%"></i></div><span class="prog-txt">{n} of {total} done</span></div>')
                for it in lst["items"]:
                    with st.container(key=f"ckrow_{it['id']}"):
                        st.checkbox(it["t"], key=check_key(it["id"]), on_change=save_progress)
                        more = link_html(it.get("go"), "More") if it.get("go") else ""
                        html(f'<p class="d">{esc(it["d"])} {more}</p>')

            def clear(items=lst["items"]):
                for it in items:
                    st.session_state[check_key(it["id"])] = False
                save_progress()

            st.button("Clear ticks on this list", key=f"clear_{lst['id']}", on_click=clear, type="tertiary")


def wellbeing():
    from urllib.parse import quote
    intro = "".join(f"<p>{esc(t)}</p>" for t in C.WB_INTRO)
    html(f"""<h1 class="hs-h1">Well-being</h1>
    <div class="calm"><b class="t">Your well-being matters!</b>{intro}</div>""")
    st.write("")
    label("Here are some ways you can take care of your well-being")
    cols = st.columns(len(C.WB_GROUPS), gap="small")
    for k, (col, g) in enumerate(zip(cols, C.WB_GROUPS)):
        with col, st.container(key=f"card_wbg_{k}"):
            st.markdown(f"#### {g['icon']} {g['h']}")
            html('<ul class="wb-tips">' + "".join(f"<li>{esc(t)}</li>" for t in g["tips"]) + "</ul>")
    st.write("")
    label("Resources")
    rcols = st.columns(2, gap="small")
    for k, r in enumerate(C.RESOURCES):
        with rcols[k % 2], st.container(key=f"card_res_wb_{k}"):
            links = "".join(f'<li><a href="{esc(l[0])}" target="_blank" rel="noopener">{esc(l[1])}</a></li>' for l in r["links"])
            html(f'<b style="font-family:var(--f-display)">{esc(r["h"])}</b><ul style="margin:.3rem 0 0">{links}</ul>')
    wa = "https://api.whatsapp.com/send/?phone=6566691771&text=" + quote("Hello, I would like to chat with a counsellor.") + "&type=phone_number&app_absent=0"
    with st.container(key="card_talk"):
        label("Additional helplines")
        html(f"""<p style="margin:0 0 .6rem">Chat with <a href="https://mindline.sg/home?wysa-tool-id=default" target="_blank" rel="noopener">Wysa</a>
        or <a href="{wa}" target="_blank" rel="noopener">National Mindline</a> (WhatsApp).</p>
        <div class="help"><div><span>Need to speak to someone? National Mindline</span><b><a href="tel:1771">1771</a></b></div>
        <div><span>Samaritans of Singapore (SOS)</span><b><a href="tel:1767">1767</a></b></div>
        <div><span>Immediate harm: 24-hour emergency medical services</span><b><a href="tel:995">995</a></b></div></div>
        <p style="margin:0;font-size:.92rem;color:var(--ink-soft)">If you or someone you know is in immediate harm, call 995 or approach your nearest A&amp;E.</p>""")


def form_done(form_id):
    if form_id in st.session_state.forms_done:
        return st.session_state.forms_done[form_id]
    if not my_email() or is_preview():
        return None
    try:
        df = storage.read("feedback")
        mine = df[(df["form_id"] == form_id) & (df["email"] == my_email())]
        if mine.empty:
            return None
        d = parse_date(mine.iloc[-1]["submitted_at"])
        return nice_date(d) if d else "an earlier date"
    except Exception:
        return None


def contact_block():
    email = contact_email()
    if email:
        return (f'<p style="margin:0"><b>Email the Pastoral team:</b> <a class="contact-mail" href="mailto:{esc(email)}">{esc(email)}</a></p>')
    return '<p style="margin:0"><b>Email the Pastoral team:</b> the address will be added here soon.</p>'


def feedback():
    init_state()
    html("""<h1 class="hs-h1">Feedback</h1>
    <p class="hs-lede" style="margin-bottom:.4rem">Tell us how things are going. It helps us make settling in easier for everyone.</p>
    <p class="caveat">Your answers go to the TAP team at MOE, with your name, so we can follow up if you need help.</p>""")
    label("Forms for you")
    t = today()
    for f in C.FORMS:
        closes = parse_date(C.FORM_CLOSES.get(f["id"], ""))
        if closes and t > closes:
            continue
        done = form_done(f["id"])
        with st.expander(f"**{f['title']}** · {f['when']}" + (" · ✓ Completed" if done else "")):
            if done:
                html(f'<div style="text-align:center"><span class="big-stamp">RECEIVED</span><p style="color:var(--ink-soft)">Thank you! You sent this form on {esc(done)}.</p></div>')
                continue
            with st.form(f"form_{f['id']}", clear_on_submit=True):
                answers = []
                for k, fl in enumerate(f["fields"]):
                    key = f"{f['id']}_{k}"
                    req = " *" if fl.get("req") else ""
                    if fl["type"] == "rating":
                        v = st.radio(fl["label"] + req, [1, 2, 3, 4, 5], index=None, horizontal=True, key=key,
                                     help=f"1 = {fl['lo']}, 5 = {fl['hi']}")
                    elif fl["type"] == "choice":
                        v = st.radio(fl["label"] + req, fl["opts"], index=None, key=key)
                        if fl.get("other"):
                            extra = st.text_input(fl["other"], key=key + "_other", max_chars=200).strip()
                            if extra:
                                v = f"Others: {extra}" if v in (None, "Others") else f"{v} (also: {extra})"
                    elif fl["type"] == "short":
                        v = st.text_input(fl["label"] + req, key=key)
                    else:
                        v = st.text_area(fl["label"] + req, key=key)
                    answers.append((fl, v))
                sent = st.form_submit_button("Send")
            if sent:
                missing = [fl["label"] for fl, v in answers if fl.get("req") and (v is None or str(v).strip() == "")]
                if missing:
                    st.error(f"Please answer: {missing[0]}")
                elif not blocked():
                    rid = uuid.uuid4().hex[:10]
                    rows = [{"submitted_at": now_iso(), "response_id": rid, "form_id": f["id"], "form_title": f["title"],
                             "question": fl["label"], "answer": "" if v is None else v, "email": my_email()} for fl, v in answers]
                    try:
                        storage.append("feedback", rows)
                        st.session_state.forms_done[f["id"]] = nice_date(t)
                        track("form", f["id"])
                        st.rerun()
                    except Exception:
                        st.error("Your answers couldn't be sent just now. Please try again in a minute.")
    st.write("")
    c1, c2 = st.columns(2, gap="medium")
    for col, p in zip([c1, c2], C.POLLS):
        with col:
            poll(p)
    with st.container(key="card_help"):
        label("Need help?")
        html(f"""<p><b>Before you arrive:</b> reply to the official email you received about your arrival arrangements.</p>
        <p><b>After you arrive:</b> speak to your hostel staff or Teacher Mentor.</p>
        <p><b>In an emergency:</b> see the {link_html('useful-info', 'emergency numbers')}.</p>
        {contact_block()}""")


# ---------------- sign in ----------------
def _welcome_rotator():
    words = C.WELCOMES
    n = len(words)
    slot = 100 / n  # each word gets an equal share of the loop, so only one shows at a time
    keyframes = (f"@keyframes hello{{0%{{opacity:0;transform:translateY(8px)}}{slot * .15:.2f}%{{opacity:1;transform:none}}"
                 f"{slot * .8:.2f}%{{opacity:1;transform:none}}{slot:.2f}%{{opacity:0;transform:translateY(-8px)}}100%{{opacity:0}}}}")
    spans = "".join(f'<span style="animation-delay:{k * 2}s">{esc(w)}</span>' for k, w in enumerate(words))
    html(f'<style>{keyframes}</style><div class="rotator" style="--dur:{n * 2}s" aria-label="Welcome">{spans}</div>')


def _code_box(purpose):
    """Shared 'enter your code' step. Returns the verified email or None."""
    p = st.session_state.get("otp") or {}
    shown = p.get("shown")
    if auth.test_mode():
        if shown:
            st.info(f"Test mode: your code is **{shown}**. (Students would get this by email.)")
        elif purpose == "signin":
            st.info("Test mode: no code was made, which means this email isn't on the student list or is inactive.")
    with st.form(f"code_form_{purpose}", clear_on_submit=True):
        code = st.text_input("6-digit code", max_chars=6, placeholder="123456", key=f"code_{purpose}")
        go = st.form_submit_button("Continue")
    if go:
        email, err = auth.verify(code, purpose=purpose)
        if email:
            return email
        st.error(err)
    return None


def login():
    _welcome_rotator()
    html('<p class="hs-lede" style="text-align:center;margin-bottom:1rem">Your companion for settling in to Singapore.</p>')
    ss = st.session_state
    if ss.get("staff_ok"):
        with st.container(key="card_login"):
            html('<p style="margin:0 0 .6rem"><b>You\'re signed in as staff.</b><br>To see what students see, '
                 'use <b>View as a student</b> in the staff area.</p>')
            if st.button("Go to staff area", type="primary", icon=":material/lock:"):
                ss.go_staff = True
                st.rerun()
        return
    step = ss.get("login_step", "email")
    with st.container(key="card_login"):
        if step == "email":
            html('<p style="margin:0 0 .5rem"><b>Sign in</b><br>Type the email address where you get our emails. We\'ll send you a 6-digit code.</p>')
            with st.form("email_form", border=False):
                email = st.text_input("Email address", placeholder="you@example.com", key="login_email")
                go = st.form_submit_button("Send me a code")
            if go:
                ok, msg = auth.start(email)
                if ok:
                    ss.login_step = "code"
                    ss.login_to = auth.clean(email)
                    st.rerun()
                else:
                    st.error(msg)
        else:
            html(f'<p style="margin:0 0 .5rem">If <b>{esc(auth.mask(ss.get("login_to", "")))}</b> is on our list, a code is on its way. '
                 f'It works for {auth.CODE_MINUTES} minutes.</p>')
            email = _code_box("signin")
            if email:
                auth.sign_in(email)
                st.session_state.student = {"email": email}
                track("sign_in", device(), page="Sign in")
                st.rerun()
            c1, c2 = st.columns(2)
            if c1.button("Send a new code", width="stretch"):
                ok, msg = auth.start(ss.get("login_to", ""))
                (st.info if ok and msg else st.success if ok else st.error)(msg or "New code sent. Use the newest code.")
            if c2.button("Use a different email", width="stretch"):
                ss.login_step = "email"
                ss.pop("otp", None)
                st.rerun()
            st.caption("No email after a few minutes? Check your spam folder and the spelling of your email. "
                       "Still stuck? Reply to the official email you got about your arrival.")


# ---------------- profile ----------------
def profile():
    init_state()
    s = me()
    html("""<h1 class="hs-h1">My profile</h1>
    <p class="hs-lede" style="margin-bottom:1rem">If anything here is wrong, email the Pastoral team (below).</p>""")
    rows = [("Name", s.get("name")), ("Email", s.get("email")), ("Level", s.get("school_level")),
            ("School", s.get("school")), ("Hostel", s.get("hostel")), ("Stage", my_stage())]
    with st.container(key="card_profile"):
        html('<div class="help">' + "".join(f'<div><span>{k}</span><b style="font-size:1rem">{esc(v) or "–"}</b></div>' for k, v in rows) + "</div>")
        html(contact_block())

    with st.container(key="card_email"):
        label("Change my email")
        ss = st.session_state
        if is_preview():
            st.caption("Students change their email here. (Not available in preview.)")
        elif ss.get("email_step") == "code":
            html(f'<p style="margin:0 0 .5rem">We sent a code to <b>{esc(ss.get("new_email", ""))}</b>. Type it here to confirm your new email.</p>')
            got = _code_box("change")
            if got and got == ss.get("new_email"):
                _change_email(got)
            if st.button("Cancel"):
                ss.email_step = None
                ss.pop("otp", None)
                st.rerun()
        else:
            st.caption("Got your school email? Change it here. We'll send a code to the new address to check it's yours.")
            with st.form("new_email_form"):
                new = st.text_input("New email address", key="new_email_input")
                go = st.form_submit_button("Send code to new email")
            if go:
                new = auth.clean(new)
                if new == my_email():
                    st.error("That's already your email.")
                elif new in set(storage.read("students")["email"].str.lower()):
                    st.error("That email is already used by another account. Please email the Pastoral team for help.")
                else:
                    ok, msg = auth.start(new, purpose="change")
                    if ok:
                        ss.email_step = "code"
                        ss.new_email = new
                        st.rerun()
                    else:
                        st.error(msg)

    st.write("")
    if not is_preview() and st.button("Sign out", type="secondary"):
        track("sign_out")
        auth.sign_out()
        st.rerun()


def _change_email(new):
    old = my_email()
    df = storage.read("students").copy()
    df.loc[df["email"].str.lower() == old, "email"] = new
    storage.replace("students", df)
    try:
        prog = storage.read("progress").copy()
        if (prog["email"] == old).any():
            prog.loc[prog["email"] == old, "email"] = new
            storage.replace("progress", prog)
    except Exception:
        pass
    st.session_state.email_step = None
    auth.sign_in(new)
    st.session_state.progress_loaded = new
    track("email_changed")
    st.success("Your email has been changed.")
    st.rerun()
