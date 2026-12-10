"""ScholarConnect: companion site for new students arriving in Singapore.

Run locally with:  streamlit run app.py
"""
import streamlit as st

import auth
import storage
import content
import nav
import staff
import styles
import views
import wall
from common import esc, html, track

st.set_page_config(page_title=content.SITE_NAME, page_icon=":material/folder:", layout="wide")
styles.inject()

ss = st.session_state

# ---------------- who is looking ----------------
real_student = auth.current_user()          # also keeps students signed in with a cookie
auth.restore_staff(read=real_student is None)   # staff stay signed in (and in preview) when a link reloads the page
preview = ss.get("preview") if ss.get("staff_ok") else None
student = preview or real_student
ss.student = student

BRAND = ('<div class="hs-brand"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M3 9a3 3 0 0 1 3-3h6l3 3h11a3 3 0 0 1 3 3v12a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3z" fill="#F7C548" stroke="#1E2B45" stroke-width="2"/><path d="M3 13h26" stroke="#1E2B45" stroke-width="2"/><circle cx="22" cy="20" r="2.2" fill="#C8423B"/></svg>'
         f'<span>{content.SITE_NAME}</span></div>')

staff_page = st.Page(staff.page, title="Staff", icon=":material/lock:", url_path="staff")

# Student pages and their addresses (also used below, so a signed-out refresh on any of them shows sign-in)
STUDENT_PATHS = {"guide": "Guide", "checklist": "Checklist", "wellbeing": "Well-being", "feedback": "Feedback",
                 "thanks": "Photo wall", "profile": "Profile"}


def _sign_in_here():
    views.login()


if student is None:
    login_page = st.Page(views.login, title="Sign in", icon=":material/login:", default=True)
    # Same address as each student page, but showing sign-in. After signing in, the student lands back on that page.
    holders = [st.Page(_sign_in_here, title=f"Sign in ({t})", url_path=path) for path, t in STUDENT_PATHS.items()]
    page = st.navigation([login_page, staff_page] + holders, position="hidden")
else:
    nav.PAGES.update({
        "home": st.Page(views.home, title="Home", icon=":material/home:", default=True),
        "guide": st.Page(views.guide, title="Guide", icon=":material/folder:", url_path="guide"),
        "checklist": st.Page(views.checklist, title="Checklist", icon=":material/edit:", url_path="checklist"),
        "wellbeing": st.Page(views.wellbeing, title="Well-being", icon=":material/favorite:", url_path="wellbeing"),
        "feedback": st.Page(views.feedback, title="Feedback", icon=":material/chat:", url_path="feedback"),
        "thanks": st.Page(wall.page, title="Photo wall", icon=":material/photo_library:", url_path="thanks"),
        "profile": st.Page(views.profile, title="Profile", icon=":material/person:", url_path="profile"),
        "staff": staff_page,
    })
    page = st.navigation(list(nav.PAGES.values()), position="top")
    if ss.pop("go_home", False):
        st.switch_page(nav.PAGES["home"])

if ss.pop("go_staff", False):
    st.switch_page(staff_page)

on_staff_page = page.title == "Staff"
is_sign_in = page.title.startswith("Sign in")
ss.current_page = page.title
if not on_staff_page:
    # The side panel is only for the staff area. On phones Streamlit keeps it for the page menu, so only hide it on wide screens.
    st.markdown('<style>@media (min-width:1100px){section[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"]{display:none !important}}</style>',
                unsafe_allow_html=True)

# ---------------- top of every page ----------------
with st.container(key="frame"):
    if preview and not on_staff_page:
        with st.container(key="previewbar", horizontal=True, vertical_alignment="center"):
            html(f'<span><b>Preview:</b> you\'re seeing the site as <b>{esc(preview.get("name"))}</b> '
                 f'({esc(preview.get("stage"))}). Nothing you do here is saved.</span>')
            if st.button("Exit preview", icon=":material/close:"):
                auth.preview_forget()
                ss.go_staff = True
                st.rerun()

    with st.container(key="topbar", horizontal=True, vertical_alignment="center", horizontal_alignment="distribute"):
        html(BRAND)
        if student is not None and not on_staff_page:
            with st.popover("Search", icon=":material/search:", key="search_pop"):
                views.search_box()

    if not on_staff_page:
        updated = storage.setting("updated_as_of", "10 Dec 2026")
        html(f'<div class="pilot"><b>Pilot</b><span>This app is updated as of {esc(updated)}. If the information or deadlines '
             'here are different from the emails sent by the MOE Pastoral Team, please follow the emails.</span></div>')

# Count each page visit once (for Reports)
if student is not None and not on_staff_page and ss.get("_last_view") != page.title:
    ss._last_view = page.title
    track("view", page=page.title)

page.run()

# ---------------- feedback button, bottom right ----------------
if student is not None and not on_staff_page:
    with st.container(key="fab"):
        if st.button("Feedback on this site", icon=":material/rate_review:", type="primary"):
            views.site_feedback_dialog()
