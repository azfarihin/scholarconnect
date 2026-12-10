"""The staff area at /staff, for the PS and TAP teams (one shared view)."""
import pandas as pd
import streamlit as st

import auth
import content as C
import storage
import wall
from common import html, now_iso, parse_date, today

SECTIONS = ["Today", "Students", "Move stages", "View as a student", "Announcements & nudges", "Timeline",
            "Photo wall", "Feedback inbox", "Reports"]
ICONS = {"Today": "🏠", "Students": "👥", "Move stages": "➡️", "View as a student": "👀", "Announcements & nudges": "📣",
         "Timeline": "🗓️", "Photo wall": "🖼️", "Feedback inbox": "💬", "Reports": "📊"}
STUDENT_COLS_HELP = ("email (required), name (required), preferred_name (what we call them, optional), nationality, "
                     "school_level, school, hostel, scholarship_type, status (active or inactive), stage (blank = Pre-Arrival)")


def _who():
    return st.session_state.get("staff_email") or "staff"


def _students():
    return storage.read("students")


def _active(df):
    return df[df["status"].str.lower() != "inactive"]


def _stage_of(row):
    s = str(row.get("stage") or "").strip()
    return s if s in C.STAGE_NAMES else C.STAGE_NAMES[0]


def _log_moves(before, after):
    """Record every stage change: who moved which student, from what, to what."""
    old = {r["email"]: _stage_of(r) for r in before.to_dict("records")}
    rows = []
    for r in after.to_dict("records"):
        if r["email"] in old and old[r["email"]] != _stage_of(r):
            rows.append({"changed_at": now_iso(), "staff": _who(), "email": r["email"], "name": r["name"],
                         "from_stage": old[r["email"]], "to_stage": _stage_of(r)})
    if rows:
        storage.append("stage_log", rows)
    return len(rows)


def _clean_students(df):
    """Tidy a student table and return (clean_df, list of problems)."""
    df = df.reindex(columns=storage.TABLES["students"]).fillna("").astype(str)
    df = df.apply(lambda c: c.str.strip())
    df = df[(df["email"] != "") | (df["name"] != "")]
    df["email"] = df["email"].str.lower()
    df["status"] = df["status"].str.lower().replace("", "active")
    df["stage"] = df["stage"].replace("", C.STAGE_NAMES[0])
    problems = []
    bad = df[~df["email"].str.match(auth.EMAIL_RE)]
    if not bad.empty:
        problems.append(f"Check these emails: {', '.join(bad['email'].replace('', '(blank)').head(5))}")
    dup = df[df["email"].duplicated(keep=False) & (df["email"] != "")]
    if not dup.empty:
        problems.append(f"These emails appear more than once: {', '.join(sorted(set(dup['email']))[:5])}")
    if (df["name"] == "").any():
        problems.append("Every student needs a name.")
    wrong = df[~df["stage"].isin(C.STAGE_NAMES)]
    if not wrong.empty:
        problems.append(f"Stage must be one of: {', '.join(C.STAGE_NAMES)}")
    return df.reset_index(drop=True), problems


def _editor(name, defaults, help_text, column_config=None):
    df, sample = storage.content(name, defaults)
    if sample:
        st.info("Showing the starting samples. Edit them and save to make them live.")
    st.caption(help_text)
    return st.data_editor(df, num_rows="dynamic", hide_index=True, key=f"ed_{name}", column_config=column_config,
                          width="stretch")


# ---------------- sections ----------------
def today_section():
    st.subheader("Today")
    df = _students()
    act = _active(df)
    try:
        activity = storage.read("activity")
    except Exception:
        activity = pd.DataFrame(columns=storage.TABLES["activity"])
    seen = set(activity["email"]) & set(act["email"])
    prog = storage.read("progress")
    total_items = sum(len(l["items"]) for l in C.CHECKLISTS)
    ticked = sum(len([x for x in t.split(",") if x]) for t in prog[prog["email"].isin(act["email"])]["ticks"])
    avg = round(ticked / (len(act) * total_items) * 100) if len(act) else 0
    sf = storage.read("site_feedback")
    new_fb = int((sf["status"].str.lower().isin(["", "new"])).sum())
    pending = int((wall.all_posts()["approved"].str.lower() == "no").sum())

    c = st.columns(5)
    c[0].metric("Active students", len(act))
    c[1].metric("Signed in at least once", len(seen))
    c[2].metric("Checklist done (average)", f"{avg}%")
    c[3].metric("New site feedback", new_fb)
    c[4].metric("Posts to approve", pending)

    st.markdown("**Students in each stage**")
    counts = act.apply(_stage_of, axis=1).value_counts().reindex(C.STAGE_NAMES, fill_value=0) if len(act) else \
        pd.Series(0, index=C.STAGE_NAMES)
    st.bar_chart(pd.DataFrame({"stage": counts.index, "students": counts.values}), x="stage", y="students",
                 horizontal=True, height=220, sort=False)

    todo = []
    if pending:
        todo.append(f"{pending} photo wall post(s) waiting for approval → **Photo wall**")
    if new_fb:
        todo.append(f"{new_fb} new site feedback message(s) → **Feedback inbox**")
    if not storage.secret("contact_email"):
        todo.append("Add the Pastoral team's contact email (`contact_email`) to the settings, so students can reach you.")
    if todo:
        st.markdown("**Needs attention**")
        for t in todo:
            st.markdown(f"- {t}")


def students_section():
    st.subheader("Students")
    df = _students()
    act = _active(df)
    st.caption(f"{len(act)} active student(s), {len(df) - len(act)} inactive. Only active students on this list can sign in. "
               "Set status to inactive to remove someone's access straight away.")

    with st.expander("Upload a CSV of students"):
        st.caption("Columns: " + STUDENT_COLS_HELP + ". Students already on the list (same email) are updated.")
        sample = pd.DataFrame([{"email": "student@example.com", "name": "Full Name", "preferred_name": "Name",
                                "nationality": "", "school_level": "JC1", "school": "", "hostel": "",
                                "scholarship_type": "", "status": "active", "stage": "Pre-Arrival"}])
        st.download_button("Download a blank template", sample.to_csv(index=False).encode("utf-8"),
                           file_name="students_template.csv", mime="text/csv")
        up = st.file_uploader("Choose CSV file", type=["csv"], key="stu_upload")
        if up is not None:
            try:
                new = pd.read_csv(up, dtype=str, keep_default_na=False)
                new.columns = [c.strip().lower().replace(" ", "_") for c in new.columns]
            except Exception:
                st.error("That file couldn't be read. Save it from Excel as 'CSV UTF-8' and try again.")
                new = None
            if new is not None:
                missing = [c for c in ("email", "name") if c not in new.columns]
                if missing:
                    st.error(f"The file needs these columns: {', '.join(missing)}")
                else:
                    merged = pd.concat([df, new.reindex(columns=storage.TABLES["students"])], ignore_index=True)
                    merged["email"] = merged["email"].str.strip().str.lower()
                    merged = merged.drop_duplicates(subset="email", keep="last")
                    clean, problems = _clean_students(merged)
                    for m in problems:
                        st.warning(m)
                    st.caption(f"Preview: {len(new)} row(s) in the file, {len(clean)} student(s) after merging.")
                    if st.button("Add these students", type="primary", disabled=bool(problems)):
                        _log_moves(df, clean)
                        storage.replace("students", clean)
                        st.success("Students saved.")
                        st.rerun()

    st.caption("Edit directly in the table. Add a row at the bottom for a new student. Then save.")
    ed = st.data_editor(
        df, num_rows="dynamic", hide_index=True, key="ed_students", width="stretch",
        column_config={
            "email": st.column_config.TextColumn("email", required=True),
            "status": st.column_config.SelectboxColumn("status", options=["active", "inactive"]),
            "stage": st.column_config.SelectboxColumn("stage", options=C.STAGE_NAMES),
        })
    clean, problems = _clean_students(ed)
    for m in problems:
        st.warning(m)
    c1, c2 = st.columns(2)
    if c1.button("Save students", type="primary", disabled=bool(problems)):
        moved = _log_moves(df, clean)
        storage.replace("students", clean)
        st.success("Saved." + (f" {moved} stage change(s) recorded." if moved else ""))
    c2.download_button("Download list as CSV", df.to_csv(index=False).encode("utf-8"), file_name="students.csv", mime="text/csv")


def move_section():
    st.subheader("Move stages")
    st.caption("Students only move when PS moves them. Pick who to move, then the new stage. Every move is recorded below.")
    df = _students()
    act = _active(df).copy()
    if act.empty:
        st.info("Add students first, on the Students section.")
        return
    act["current"] = act.apply(_stage_of, axis=1)

    cols = st.columns(3)
    now_in = cols[0].multiselect("Currently in", C.STAGE_NAMES, key="mv_stage")
    filt = {}
    for k, col in enumerate(["school", "school_level", "hostel", "nationality", "scholarship_type"]):
        opts = sorted(x for x in act[col].unique() if x)
        if opts:
            filt[col] = cols[(k + 1) % 3].multiselect(col.replace("_", " ").capitalize(), opts, key=f"mv_{col}")
    group = act
    if now_in:
        group = group[group["current"].isin(now_in)]
    for col, vals in filt.items():
        if vals:
            group = group[group[col].isin(vals)]

    names = group.apply(lambda r: f"{r['name']} ({r['email']})", axis=1).tolist() if len(group) else []
    chosen = st.multiselect(f"Students to move ({len(group)} match)", names, default=names, key="mv_pick")
    # Suggest the stage after the one most of this group is in now
    common = group["current"].mode().iloc[0] if len(group) else C.STAGE_NAMES[0]
    nxt = min(C.STAGE_NAMES.index(common) + 1, len(C.STAGE_NAMES) - 1)
    target = st.selectbox("Move them to", C.STAGE_NAMES, index=nxt, key=f"mv_target_{common}")
    if flash := st.session_state.pop("mv_flash", None):
        st.success(flash)
    if st.button(f"Move {len(chosen)} student(s) to {target}", type="primary", disabled=not chosen):
        emails = {n.rsplit("(", 1)[1].rstrip(")") for n in chosen}
        new = df.copy()
        new.loc[new["email"].isin(emails), "stage"] = target
        moved = _log_moves(df, new)
        storage.replace("students", new)
        st.session_state.mv_flash = (f"Moved {moved} student(s) to {target}." if moved
                                     else f"Nobody moved: they were already in {target}.")
        st.rerun()

    st.markdown("**Recent moves**")
    log = storage.read("stage_log")
    if log.empty:
        st.caption("No moves yet.")
    else:
        st.dataframe(log.iloc[::-1].head(50), hide_index=True, width="stretch")


def preview_section():
    st.subheader("View as a student")
    st.caption("See the site exactly as a student does. Nothing you do in preview is saved: ticks, votes, forms and posts are ignored.")
    df = _active(_students())
    how = st.radio("Preview as", ["A student on the list", "Any student at a stage"], horizontal=True)
    if how == "A student on the list":
        if df.empty:
            st.info("There are no students on the list yet.")
            return
        recs = df.to_dict("records")
        pick = st.selectbox("Student", range(len(recs)), format_func=lambda i: f"{recs[i]['name']} · {_stage_of(recs[i])}")
        who = dict(recs[pick])
    else:
        stage = st.selectbox("Stage", C.STAGE_NAMES)
        who = {"email": "", "name": "Sample student", "preferred_name": "", "stage": stage, "status": "active",
               "school_level": "JC1", "school": "", "hostel": "", "nationality": "", "scholarship_type": ""}
    who["stage"] = _stage_of(who)
    if st.button("Start preview", type="primary", icon=":material/visibility:"):
        auth.preview_remember(who)
        st.session_state._preview_closed = False
        st.session_state.go_home = True
        st.rerun()


def announcements_section():
    st.subheader("Announcements & nudges")
    with st.container(border=True):
        st.markdown("**\"Updated as of\" date** in the yellow banner at the top of every student page")
        cur = storage.setting("updated_as_of", "10 Dec 2026")
        a, b = st.columns([3, 1], vertical_alignment="bottom")
        new = a.text_input("Updated as of", value=cur, key="upd_asof", help="For example: 10 Dec 2026. Change it whenever you update the content.")
        if b.button("Save date", key="save_asof"):
            if new.strip():
                storage.upsert("settings", "key", {"key": "updated_as_of", "value": new.strip(), "updated_at": now_iso(),
                                                   "updated_by": _who()})
                st.success(f"Saved. The banner now says: updated as of {new.strip()}.")
            else:
                st.error("Please type a date.")
    st.markdown("**Announcements** show on Home.")
    ed = _editor("announcements", C.DEFAULT_ANNOUNCEMENTS,
                 "Link: a guide section (e.g. phone-line, faq-leave) or a page (checklist, wellbeing, feedback, thanks). "
                 "Pinned: yes puts a MUST READ stamp on it. Stages: leave blank for everyone, or list stages separated by commas.",
                 {"pinned": st.column_config.SelectboxColumn("pinned", options=["yes", "no"]),
                  "stages": st.column_config.TextColumn("stages", help="e.g. Pre-Arrival, Arrival")})
    if st.button("Save announcements", type="primary"):
        storage.replace("announcements", ed)
        st.success("Saved. Students see these on Home now.")

    st.divider()
    st.markdown("**Nudges** remind students about a checklist item. Each nudge shows on Home until the student ticks that item.")
    ed2 = _editor("nudges", C.DEFAULT_NUDGES, "item_id: which checklist item it's about (see the list below). "
                  "Stages: who sees it. Active: no hides it.",
                  {"item_id": st.column_config.SelectboxColumn("item_id", options=list(C.CHECK_ITEMS)),
                   "active": st.column_config.SelectboxColumn("active", options=["yes", "no"])})
    with st.expander("Checklist item ids"):
        st.dataframe(pd.DataFrame(list(C.CHECK_ITEMS.items()), columns=["item_id", "checklist item"]), hide_index=True)
    if st.button("Save nudges", type="primary"):
        storage.replace("nudges", ed2)
        st.success("Saved.")


def timeline_section():
    st.subheader("Timeline")
    ed = _editor("events", C.DEFAULT_EVENTS,
                 "These dates drive 'Next up' and 'Your journey at a glance' on Home. Date as YYYY-MM-DD. "
                 "Label is optional text shown instead of the date, e.g. 'Mid Jan'.")
    if st.button("Save timeline", type="primary"):
        bad = [r["title"] for r in ed.to_dict("records") if r["title"] and not parse_date(r["date"])]
        if bad:
            st.error(f"Fix the date for: {bad[0]} (use YYYY-MM-DD).")
        else:
            storage.replace("events", ed)
            st.success("Saved.")


def _set_post(post, status):
    row = {k: post.get(k, "") for k in storage.TABLES["notes"]}
    row["approved"] = status
    storage.upsert("notes", "note_id", row)


def wall_section():
    st.subheader("Photo wall")
    st.caption("Show on wall: students can see it. Hide: takes it off the wall but keeps it here. "
               "Delete for good: removes it completely.")
    df = wall.all_posts()
    tabs = st.tabs(["Waiting for approval", "On the wall", "Hidden", "Download"])
    groups = {"no": tabs[0], "yes": tabs[1], "hidden": tabs[2]}
    for status, tab in groups.items():
        with tab:
            posts = df[df["approved"].str.lower() == status].iloc[::-1].to_dict("records")
            if not posts:
                st.caption("Nothing here.")
            for p in posts:
                with st.container(border=True):
                    c1, c2 = st.columns([1, 2])
                    raw = wall.photo_bytes(p)
                    if raw:
                        c1.image(raw, width="stretch")
                    else:
                        c1.caption("No photo")
                    with c2:
                        if p.get("to"):
                            st.markdown(f"**To {p['to']}**")
                        st.write(p.get("message") or "")
                        st.caption(f"From: {p.get('from') or '–'} · posted by {p.get('email') or '–'} · {p['created_at'][:16].replace('T', ' ')}")
                        b = st.columns(2)
                        if status != "yes" and b[0].button("Show on wall", key=f"ok_{p['note_id']}", type="primary"):
                            _set_post(p, "yes")
                            st.rerun()
                        if status != "hidden" and b[1].button("Hide", key=f"hide_{p['note_id']}"):
                            _set_post(p, "hidden")
                            st.rerun()
                        if wall.delete_button(p, f"staff_{p['note_id']}", "Delete for good"):
                            st.rerun()
    with tabs[3]:
        posts = wall.approved_posts()
        st.caption("Save everything before the pilot ends: each post as a PNG, the whole wall as one PNG, and a spreadsheet.")
        st.download_button("Download all approved posts (zip)", wall.zip_of_posts(posts), file_name="photo_wall.zip",
                           mime="application/zip", icon=":material/download:", disabled=not posts)


def inbox_section():
    st.subheader("Feedback inbox")
    t1, t2 = st.tabs(["Site feedback button", "Feedback forms"])
    names = _students().set_index("email")["name"].to_dict()
    with t1:
        sf = storage.read("site_feedback")
        if sf.empty:
            st.caption("No feedback yet. Students send it with the Feedback button at the bottom right of every page.")
        else:
            view = sf.iloc[::-1].copy()
            view.insert(1, "student", view["email"].map(lambda e: names.get(e, e or "–")))
            view["status"] = view["status"].replace("", "new")
            ratings = pd.to_numeric(sf["rating"], errors="coerce").dropna()
            if len(ratings):
                st.metric("Average 'easy to use' rating", f"{ratings.mean():.1f} / 5", help=f"From {len(ratings)} rating(s)")
            ed = st.data_editor(view, hide_index=True, key="ed_sitefb", width="stretch",
                                disabled=[c for c in view.columns if c != "status"],
                                column_config={"status": st.column_config.SelectboxColumn("status", options=["new", "read", "done"])})
            c1, c2 = st.columns(2)
            if c1.button("Save statuses", type="primary"):
                storage.replace("site_feedback", ed.drop(columns=["student"]).iloc[::-1])
                st.success("Saved.")
            c2.download_button("Download as CSV", view.to_csv(index=False).encode("utf-8"), file_name="site_feedback.csv", mime="text/csv")
    with t2:
        df = storage.read("feedback")
        if df.empty:
            st.caption("No form responses yet.")
        else:
            df = df.copy()
            df["student"] = df["email"].map(lambda e: names.get(e, e or "–"))
            pick = st.selectbox("Form", sorted(df["form_title"].unique()))
            sub = df[df["form_title"] == pick]
            wide = sub.pivot_table(index=["submitted_at", "response_id", "student"], columns="question", values="answer",
                                   aggfunc="first").reset_index()
            st.caption(f"{len(wide)} response(s)")
            st.dataframe(wide.drop(columns=["response_id"]), hide_index=True, width="stretch")
            st.download_button("Download as CSV", wide.to_csv(index=False).encode("utf-8"), file_name=f"{pick}.csv", mime="text/csv")


def reports_section():
    st.subheader("Reports")
    act = storage.read("activity")
    if act.empty:
        st.caption("No activity yet. Numbers appear here as students use the site.")
        return
    act = act.copy()
    act["day"] = act["ts"].str[:10]
    span = st.radio("Period", ["Last 7 days", "Last 30 days", "Everything"], horizontal=True, index=2)
    if span != "Everything":
        days = 7 if span == "Last 7 days" else 30
        cutoff = (pd.Timestamp(today()) - pd.Timedelta(days=days)).strftime("%Y-%m-%d")
        act = act[act["day"] >= cutoff]
    views = act[act["action"] == "view"]
    users = act[~act["email"].isin(["", "(not signed in)"])]["email"].nunique()
    c = st.columns(4)
    c[0].metric("Students who used the site", users)
    c[1].metric("Sign-ins", int((act["action"] == "sign_in").sum()))
    c[2].metric("Page views", len(views))
    c[3].metric("Searches", int((act["action"] == "search").sum()))

    l, r = st.columns(2)
    with l:
        st.markdown("**Page views by page**")
        if len(views):
            st.bar_chart(views["page"].value_counts(), horizontal=True, height=260)
        st.markdown("**Guide sections opened**")
        g = act[act["action"] == "guide_section"]["detail"].value_counts()
        if len(g):
            st.bar_chart(g, horizontal=True, height=300)
    with r:
        st.markdown("**Visits per day**")
        per_day = views.groupby("day").size()
        if len(per_day):
            st.line_chart(per_day, height=220)
        st.markdown("**Top searches**")
        s = act[act["action"] == "search"]["detail"].str.lower().value_counts().head(15)
        st.dataframe(s.rename("times").rename_axis("searched for"), width="stretch")
        st.markdown("**Devices used to sign in**")
        dev = act[(act["action"] == "sign_in") & (act["detail"] != "")]["detail"].value_counts()
        if len(dev):
            st.dataframe(dev.rename("sign-ins").rename_axis("device"), width="stretch")
        else:
            st.caption("Shows once students sign in.")
        st.markdown("**Other actions**")
        other = act[act["action"].isin(["download", "wall_post", "vote", "form", "site_feedback", "search_open"])]["action"].value_counts()
        st.dataframe(other.rename("times").rename_axis("action"), width="stretch")
    st.download_button("Download all activity (CSV)", act.drop(columns=["day"]).to_csv(index=False).encode("utf-8"),
                       file_name="activity.csv", mime="text/csv")


# ---------------- sign in ----------------
def _staff_sign_in():
    ss = st.session_state
    if not auth.staff_uses_code():
        # Local testing only: no staff emails set, so fall back to admin_password.
        with st.form("staff_login"):
            given = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in"):
                if auth.staff_check(given):
                    ss.staff_ok = True
                    ss.staff_email = "staff"
                    st.rerun()
                else:
                    st.error("That password isn't right.")
        return

    if ss.get("staff_step") != "code":
        st.caption("Sign in with your staff email. We'll send you a 6-digit code.")
        with st.form("staff_email_form"):
            email = st.text_input("Staff email", placeholder="name@moe.gov.sg", key="staff_email_in")
            go = st.form_submit_button("Send me a code")
        if go:
            ok, msg = auth.start(email, purpose="staff")
            if ok:
                ss.staff_step = "code"
                ss.staff_to = auth.clean(email)
                st.rerun()
            else:
                st.error(msg)
        return

    st.caption(f"If {auth.mask(ss.get('staff_to', ''))} is on the staff list, a code is on its way. "
               f"It works for {auth.CODE_MINUTES} minutes. Check your junk or quarantine folder if it doesn't arrive.")
    p = ss.get("otp") or {}
    if auth.test_mode():
        if p.get("shown"):
            st.info(f"Test mode: your code is **{p['shown']}**.")
        else:
            st.info("Test mode: no code was made, which means this email isn't on the staff list.")
    with st.form("staff_code_form", clear_on_submit=True):
        code = st.text_input("6-digit code", max_chars=6, placeholder="123456")
        go = st.form_submit_button("Sign in")
    if go:
        email, err = auth.verify(code, purpose="staff")
        if email:
            ss.staff_ok = True
            ss.staff_email = email
            ss.staff_step = None
            auth.staff_remember(email)
            st.rerun()
        else:
            st.error(err)
    c1, c2 = st.columns(2)
    if c1.button("Send a new code", width="stretch"):
        ok, msg = auth.start(ss.get("staff_to", ""), purpose="staff")
        (st.info if ok and msg else st.success if ok else st.error)(msg or "New code sent. Use the newest code.")
    if c2.button("Use a different email", width="stretch"):
        ss.staff_step = None
        ss.pop("otp", None)
        st.rerun()


# ---------------- page ----------------
def page():
    with st.container(key="staffwrap"):
        html('<h1 class="hs-h1">Staff</h1>')
    if not auth.staff_configured():
        st.warning("Staff sign-in isn't set up yet. Add the staff emails (staff_emails) to the app's secrets. See README.md.")
        return
    ss = st.session_state
    if not ss.get("staff_ok"):
        _staff_sign_in()
        return

    b = storage.backend()
    if b != "Google Sheets":
        st.warning(f"Saving to: **{b}**. Data here is wiped when the app restarts on Streamlit Cloud.")
        why = storage.sheets_problem()
        if why:
            st.error(f"Why the Google Sheet isn't connected: {why}")
    with st.expander("Check the Google Sheet connection"):
        if st.button("Test the connection"):
            ok, msg = storage.test_connection()
            (st.success if ok else st.error)(msg)
    if auth.test_mode():
        st.error("Test mode is ON: sign-in codes show on screen instead of being emailed. Turn it off before students use the site.")
    elif not auth.smtp_ready():
        st.error("Email sending isn't set up, so students can't get sign-in codes. Add the [smtp] settings to the secrets.")

    with st.sidebar:
        st.markdown(f"**Staff area**  \n{ss.get('staff_email', 'staff')}")
        # Remember the section in the address, so a refresh stays on it
        if "staff_section" not in ss:
            want = st.query_params.get("s", "")
            ss.staff_section = next((x for x in SECTIONS if x.lower().replace(" ", "-").replace("&", "and") == want), SECTIONS[0])
        section = st.radio("Go to", SECTIONS, format_func=lambda s: f"{ICONS[s]}  {s}", key="staff_section",
                           label_visibility="collapsed")
        st.query_params["s"] = section.lower().replace(" ", "-").replace("&", "and")
        st.divider()
        if st.button("Sign out of staff", width="stretch"):
            auth.staff_forget()
            st.query_params.clear()
            st.rerun()

    {"Today": today_section, "Students": students_section, "Move stages": move_section,
     "View as a student": preview_section, "Announcements & nudges": announcements_section,
     "Timeline": timeline_section, "Photo wall": wall_section, "Feedback inbox": inbox_section,
     "Reports": reports_section}[section]()
