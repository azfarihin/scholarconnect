"""Where the app saves things.

If Google Sheets details are in .streamlit/secrets.toml (or Streamlit Cloud
Secrets), everything is saved to that Google Sheet, one tab per table.
Otherwise it falls back to CSV files in a local data/ folder. That is fine for
testing on your laptop, but on Streamlit Cloud those files are wiped whenever
the app restarts.
"""
import json
import os
import threading

import pandas as pd
import streamlit as st

# New columns are always added at the end, so older saved tables still line up.
TABLES = {
    "students": ["email", "name", "preferred_name", "nationality", "school_level", "school", "hostel",
                 "scholarship_type", "status", "stage"],
    "progress": ["email", "ticks", "updated_at"],
    "feedback": ["submitted_at", "response_id", "form_id", "form_title", "question", "answer", "email"],
    "site_feedback": ["submitted_at", "email", "page", "rating", "message", "status", "found", "looking_for", "device"],
    "poll_votes": ["voted_at", "poll_id", "option", "session"],
    # Photos are stored as compressed text split over three cells (Google Sheets limits each cell to 50,000 characters).
    "notes": ["created_at", "to", "message", "from", "approved", "email", "note_id", "photo_a", "photo_b", "photo_c"],
    "announcements": ["date", "title", "body", "link", "pinned", "stages"],
    "nudges": ["message", "item_id", "stages", "active"],
    "events": ["date", "label", "title", "link"],
    "stage_log": ["changed_at", "staff", "email", "name", "from_stage", "to_stage"],
    "activity": ["ts", "email", "page", "action", "detail"],
    "settings": ["key", "value", "updated_at", "updated_by"],
}

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")
_lock = threading.Lock()


def secret(key, default=None):
    """Read a value from secrets without crashing when there is no secrets file."""
    try:
        return st.secrets.get(key, default)
    except Exception:
        return default


def _find(name):
    """A setting at the top of the secrets, or (if it was pasted below a [section] by mistake) inside one."""
    val = secret(name)
    if val:
        return val
    try:
        for k in st.secrets:
            sec = st.secrets[k]
            if hasattr(sec, "get") and sec.get(name):
                return sec.get(name)
    except Exception:
        pass
    return None


def _parse_key(raw):
    """Read the pasted JSON key, forgiving stray spaces, quotes or text around it."""
    text = str(raw).strip()
    a, b = text.find("{"), text.rfind("}")
    if a == -1 or b == -1:
        raise ValueError("no { … } found")
    return json.loads(text[a:b + 1], strict=False)


def _service_account():
    """The Google service account key: either the whole JSON file pasted into
    `gcp_service_account_json`, or its values under [gcp_service_account]."""
    raw = _find("gcp_service_account_json")
    if raw:
        try:
            return _parse_key(raw)
        except Exception:
            return {}
    try:
        return dict(secret("gcp_service_account", {}) or {})
    except Exception:
        return {}


def _sheet_url():
    return str(_find("sheet_url") or "").strip()


def _has_sheets():
    """True only when real Google Sheets details are filled in (not the example placeholders)."""
    url = _sheet_url()
    key = str(_service_account().get("private_key", ""))
    return url.startswith("https://docs.google.com/spreadsheets/") and "BEGIN PRIVATE KEY" in key


def sheets_problem():
    """Plain-language reason the Google Sheet isn't connected, or '' if the settings look complete."""
    url = _sheet_url()
    if not url:
        return "sheet_url is missing. Put it on the first line of the Secrets."
    if not url.startswith("https://docs.google.com/spreadsheets/"):
        return f"sheet_url doesn't look like a Google Sheet link (it starts with \"{url[:30]}\")."
    raw = _find("gcp_service_account_json")
    if not raw and not secret("gcp_service_account"):
        return "The key file is missing. Add gcp_service_account_json = \'\'\' … \'\'\' above [smtp]."
    if raw:
        try:
            info = _parse_key(raw)
        except Exception as e:
            return f"The pasted key file can't be read ({str(e)[:80]}). Copy the whole .json file again, from {{ to }}."
    else:
        info = _service_account()
    if "BEGIN PRIVATE KEY" not in str(info.get("private_key", "")):
        return "The key file has no private_key. Make sure you pasted the .json file you downloaded from Keys."
    if not info.get("client_email"):
        return "The key file has no client_email. Paste the whole .json file again."
    return ""


def test_connection():
    """Try to open the Sheet. Returns (ok, message)."""
    problem = sheets_problem()
    if problem:
        return False, problem
    try:
        import gspread
        gc = gspread.service_account_from_dict(_service_account())
        book = gc.open_by_url(_sheet_url())
        return True, f"Connected to \"{book.title}\"."
    except Exception as e:
        msg = f"{type(e).__name__}: {e}"
        bot = _service_account().get("client_email", "the bot email")
        if "PermissionError" in msg or "403" in msg and "permission" in msg.lower():
            return False, f"The Sheet isn't shared with {bot}. Share it as Editor."
        if "SpreadsheetNotFound" in msg or "404" in msg:
            return False, f"The Sheet wasn't found. Check sheet_url, and that it's shared with {bot} as Editor."
        if "has not been used" in msg or "is disabled" in msg or "SERVICE_DISABLED" in msg:
            return False, "An API is switched off. In Google Cloud, enable both Google Sheets API and Google Drive API."
        if "invalid_grant" in msg or "Invalid JWT" in msg:
            return False, "Google rejected the key. Create a new JSON key and paste it again."
        return False, msg[:300]


def backend():
    return "Google Sheets" if _has_sheets() else "Local CSV (testing only)"


@st.cache_resource(show_spinner=False)
def _book():
    import gspread
    gc = gspread.service_account_from_dict(_service_account())
    return gc.open_by_url(_sheet_url())


def _worksheet(name):
    import gspread
    book = _book()
    cols = TABLES[name]
    try:
        ws = book.worksheet(name)
        if ws.row_values(1) != cols:
            ws.update([cols], "A1")
    except gspread.WorksheetNotFound:
        ws = book.add_worksheet(title=name, rows=500, cols=len(cols))
        ws.append_row(cols)
    return ws


def _csv(name):
    return os.path.join(DATA_DIR, f"{name}.csv")


def _read_raw(name):
    cols = TABLES[name]
    if _has_sheets():
        rows = _worksheet(name).get_all_values()
        body = rows[1:] if rows else []
        width = len(cols)
        df = pd.DataFrame([(r + [""] * width)[:width] for r in body], columns=cols) if body else pd.DataFrame(columns=cols)
    else:
        path = _csv(name)
        df = pd.read_csv(path, dtype=str, keep_default_na=False) if os.path.exists(path) else pd.DataFrame(columns=cols)
    return df.reindex(columns=cols).fillna("").astype(str)


@st.cache_data(ttl=60, show_spinner=False)
def read(name):
    """Return a table as a DataFrame (all values as text). Cached for a minute."""
    return _read_raw(name)


def _append_raw(name, rows, sheets):
    cols = TABLES[name]
    values = [[str(r.get(c, "")) for c in cols] for r in rows]
    with _lock:
        if sheets:
            _worksheet(name).append_rows(values, value_input_option="RAW")
        else:
            os.makedirs(DATA_DIR, exist_ok=True)
            df = pd.concat([_read_raw(name), pd.DataFrame(values, columns=cols)], ignore_index=True)
            df.to_csv(_csv(name), index=False)


def append(name, rows):
    """Add one row (dict) or several rows (list of dicts) to a table."""
    if isinstance(rows, dict):
        rows = [rows]
    _append_raw(name, rows, _has_sheets())
    read.clear()


def append_later(name, rows):
    """Add rows in the background so the page doesn't wait (used for activity tracking).
    If saving fails, the page carries on and the row is skipped."""
    if isinstance(rows, dict):
        rows = [rows]
    sheets = _has_sheets()
    if sheets:
        _book()  # open the Sheet now, while Streamlit is still running this page

    def work():
        try:
            _append_raw(name, rows, sheets)
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def replace(name, df):
    """Overwrite a whole table (used by the Staff page editors)."""
    cols = TABLES[name]
    df = df.reindex(columns=cols).fillna("").astype(str)
    with _lock:
        if _has_sheets():
            ws = _worksheet(name)
            ws.clear()
            ws.update([cols] + df.values.tolist())
        else:
            os.makedirs(DATA_DIR, exist_ok=True)
            df.to_csv(_csv(name), index=False)
    read.clear()


def upsert(name, key, row):
    """Update the row whose `key` column matches row[key], or add it if there is none."""
    cols = TABLES[name]
    values = [str(row.get(c, "")) for c in cols]
    with _lock:
        if _has_sheets():
            ws = _worksheet(name)
            keys = ws.col_values(cols.index(key) + 1)
            target = str(row[key])
            if target in keys[1:]:
                r = keys.index(target, 1) + 1
                ws.update([values], f"A{r}")
            else:
                ws.append_row(values, value_input_option="RAW")
        else:
            os.makedirs(DATA_DIR, exist_ok=True)
            df = _read_raw(name)
            mask = df[key] == str(row[key])
            if mask.any():
                df.loc[mask, cols] = values
            else:
                df = pd.concat([df, pd.DataFrame([values], columns=cols)], ignore_index=True)
            df.to_csv(_csv(name), index=False)
    read.clear()


def delete_rows(name, key, value):
    """Delete the row(s) whose `key` column equals value."""
    cols = TABLES[name]
    target = str(value)
    with _lock:
        if _has_sheets():
            ws = _worksheet(name)
            keys = ws.col_values(cols.index(key) + 1)
            for r in sorted((i + 1 for i, k in enumerate(keys) if i > 0 and k == target), reverse=True):
                ws.delete_rows(r)
        else:
            df = _read_raw(name)
            df[df[key] != target].to_csv(_csv(name), index=False)
    read.clear()


def setting(key, default=""):
    """A single site setting saved by staff (e.g. the 'updated as of' date)."""
    try:
        df = read("settings")
        hit = df[df["key"] == key]
        if not hit.empty and str(hit.iloc[-1]["value"]).strip():
            return str(hit.iloc[-1]["value"]).strip()
    except Exception:
        pass
    return default


def content(name, defaults):
    """Staff-editable content: the saved table, or the starting samples if nothing is saved yet."""
    try:
        df = read(name)
    except Exception:
        df = pd.DataFrame()
    if df.empty:
        return pd.DataFrame(defaults, columns=TABLES[name]).fillna("").astype(str), True
    return df, False
