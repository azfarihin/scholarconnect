# ScholarConnect

A pilot companion site for new students arriving in Singapore, built in Streamlit.
Students sign in with a one-time code sent to their email. PS and TAP manage everything at `/staff`.

## What's in the folder

| File | What it does |
|---|---|
| `app.py` | Starts the app: who's signed in, the menu, search, pilot banner, feedback button |
| `views.py` | Student pages: Sign in, Home, Guide, Checklist, Well-being, Feedback, Profile |
| `wall.py` | The photo wall, and turning posts into downloadable images |
| `staff.py` | The staff area |
| `auth.py` | Email code sign-in for students and staff |
| `common.py` | Shared helpers, including activity tracking |
| `content.py` + `content.json` | Guide text, checklist, polls, forms, search keywords |
| `storage.py` | Saves to Google Sheets (or local CSV files when testing) |
| `styles.py` | The look |
| `.streamlit/secrets.toml` | Settings for testing on your laptop (test mode on). Never uploaded to GitHub. |
| `.streamlit/secrets.toml.example` | Template for the real settings |
| `data/students.csv` | Two sample students for testing |

## For students

- **Sign in:** type their email, get a 6-digit code, stay signed in for 30 days on that phone.
- **Search** (top right): matches common words like "SIM", "luggage", "money", "stay out" to the right section.
- **Home:** nudges for unticked tasks, next date, to-do list, announcements for their stage, timeline.
- **Checklist:** ticks autosave.
- **Photo wall:** post a photo and/or note (staff approve first). Download the wall or any post as a PNG.
- **Feedback button** (bottom right, every page): feedback about this new site, goes to TAP.
- **Profile:** their details and a way to change email (with a code to the new address).

## For staff (`/staff`)

| Section | What it's for |
|---|---|
| Today | Counts at a glance and what needs attention |
| Students | Add, edit, deactivate, upload CSV |
| Move stages | PS moves students between stages (by group or one by one). Every move is logged. |
| View as a student | See the site as any student or stage. Nothing is saved in preview. |
| Announcements & nudges | What shows on Home, and for which stages |
| Timeline | Dates for "Next up" and the journey timeline |
| Photo wall | Approve or hide posts; download everything as a zip |
| Feedback inbox | Feedback-button messages and form responses |
| Reports | Visits, sign-ins, searches, guide sections opened, downloads |

Students only change stage when PS moves them.

## What saves where (Google Sheet tabs)

`students`, `progress` (ticks), `feedback` (forms), `site_feedback` (button), `poll_votes`, `notes` (photo wall,
photos stored as compressed text), `announcements`, `nudges`, `events`, `stage_log`, `activity` (for Reports).
The app creates the tabs itself.

## Run it on your laptop (Windows)

1. Unzip the folder. In VS Code: **File → Open Folder**, go into the `scholarconnect` folder, **Select Folder**.
2. **Terminal → New Terminal**, paste and press Enter:

```
python -m venv venv; Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned; venv\Scripts\activate; pip install -r requirements.txt; streamlit run app.py
```

Next time: `Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned; venv\Scripts\activate; streamlit run app.py`

Test students: `minh.anh@example.com`, `siti.aisyah@example.com` (code shows on screen in test mode).
Staff: http://localhost:8501/staff, password `staff123` (on a laptop with no `staff_emails` set). With `staff_emails` set, officers get a code by email instead.

## Going live (Streamlit Cloud → Settings → Secrets)

See `secrets.toml.example`. You need:
1. `[smtp]` – the email account that sends codes (ask DxD).
2. `cookie_secret` – any long random string.
3. `staff_emails` – the PS/TAP officers who can open `/staff`. They sign in with a code sent to their email.
4. `contact_email` – the Pastoral team's email for students.
5. `sheet_url` + `[gcp_service_account]` – the Google Sheet (steps below).
6. `otp_test_mode = false` for real students. For a demo only, `true` plus `[demo_students]`.

## Connect Google Sheets (one-time)

1. Create an empty Google Sheet. Copy its link.
2. console.cloud.google.com → new project → enable **Google Sheets API** and **Google Drive API**.
3. Credentials → **Create credentials → Service account** → open it → **Keys → Add key → JSON**.
4. Share the Sheet with the service account's email (ends in `iam.gserviceaccount.com`) as **Editor**.
5. Put `sheet_url` and the JSON values under `[gcp_service_account]` in the secrets.

The Sheet will hold students' names, emails and photos. Check with DxD before real student data goes in.
