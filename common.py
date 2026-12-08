"""Small helpers shared by the student pages, the photo wall and the staff area."""
import datetime as dt
import html as _html
from zoneinfo import ZoneInfo

import streamlit as st

import content as C
import storage

SG = ZoneInfo("Asia/Singapore")


# ---------------- display ----------------
def html(s):
    """Render HTML. Lines are stripped so Markdown never treats indented HTML as code."""
    st.markdown("\n".join(l.strip() for l in s.splitlines() if l.strip()), unsafe_allow_html=True)


def esc(s):
    return _html.escape(str(s or ""))


def label(title, sample=""):
    html(f'<div class="hs-label"><b>{esc(title)}</b>{f"<span class=hs-sample>{esc(sample)}</span>" if sample else ""}</div>')


def link_html(link, text):
    url = C.route(link)
    if not url:
        return ""
    target = "_blank" if url.startswith("http") else "_self"
    return f'<a href="{esc(url)}" target="{target}">{esc(text)}</a>'


# ---------------- dates ----------------
def today():
    return dt.datetime.now(SG).date()


def now_iso():
    return dt.datetime.now(SG).isoformat(timespec="seconds")


def parse_date(s):
    try:
        return dt.date.fromisoformat(str(s).strip()[:10])
    except ValueError:
        return None


def short_date(d):
    return f"{d.day} {d.strftime('%b')}"


def nice_date(d):
    return f"{d.day} {d.strftime('%b %Y')}"


# ---------------- who is looking ----------------
def me():
    """The student whose site this is: the signed-in student, or the student a staff member is previewing."""
    return st.session_state.get("student") or {}


def my_email():
    return me().get("email", "")


def first_name():
    s = me()
    return (s.get("preferred_name") or s.get("name") or "").strip()


def is_preview():
    return bool(st.session_state.get("preview"))


def blocked():
    """Call before saving anything. In staff preview, nothing is saved."""
    if is_preview():
        st.toast("Preview mode: nothing is saved.", icon=":material/visibility:")
        return True
    return False


def stage_index():
    """(index of this student's stage, list of stage names). PS sets each student's stage on the Staff page."""
    names = C.STAGE_NAMES
    stage = (me().get("stage") or "").strip()
    return (names.index(stage) if stage in names else 0), names


def my_stage():
    i, names = stage_index()
    return names[i]


def for_my_stage(stages_text):
    """True if a row meant for these stages (comma-separated; blank = everyone) applies to this student."""
    wanted = [s.strip().lower() for s in str(stages_text or "").split(",") if s.strip()]
    return not wanted or my_stage().lower() in wanted


def check_key(item_id):
    return f"ck_{item_id}"


def contact_email():
    return str(storage.secret("contact_email", "") or "")


def device():
    """Phone, tablet or computer, worked out from the browser."""
    try:
        ua = (st.context.headers.get("User-Agent") or "").lower()
    except Exception:
        return ""
    if "ipad" in ua or ("android" in ua and "mobile" not in ua) or "tablet" in ua:
        return "Tablet"
    if "mobi" in ua or "iphone" in ua or "android" in ua:
        return "Phone"
    return "Computer" if ua else ""


# ---------------- tracking ----------------
def track(action, detail="", page=None):
    """Record what students do, for the Reports section. Never blocks the page."""
    if is_preview():
        return
    try:
        storage.append_later("activity", {"ts": now_iso(), "email": my_email() or "(not signed in)",
                                          "page": page or st.session_state.get("current_page", ""),
                                          "action": action, "detail": str(detail)[:200]})
    except Exception:
        pass
