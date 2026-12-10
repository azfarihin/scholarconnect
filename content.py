"""All site content: the guide, well-being page, checklist and default samples.

The text comes from content.json. Edit the guide text there.
Announcements, timeline dates and stage dates can also be edited by staff
on the Staff page; the values here are only the starting samples.
"""
import html as _html
import json
import os
import re

SITE_NAME = "ScholarConnect"

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "content.json"), encoding="utf-8") as f:
    _RAW = json.load(f)

# Pages other than guide chapters that content can link to
PAGE_PATHS = {"home": "/", "guide": "/guide", "checklist": "/checklist", "wellbeing": "/wellbeing",
              "feedback": "/feedback", "thanks": "/thanks"}

CHAPTER_IDS = [c["id"] for c in _RAW["CHAPTERS"]]


def route(link):
    """Turn a link name (chapter id or page name) into a URL inside the app."""
    link = (link or "").strip()
    if not link:
        return ""
    if link.startswith("http"):
        return link
    if link in CHAPTER_IDS:
        return f"/guide?ch={link}"
    return PAGE_PATHS.get(link, "")


def _fix_links(s):
    """Point in-page links (#packing) at the right Streamlit page, and drop
    the prototype's Copy button (it needs JavaScript, which Streamlit strips)."""
    s = re.sub(r'href="#([a-z-]+)"', lambda m: f'href="{route(m.group(1))}" target="_self"', s)
    s = re.sub(r'<button type="button" data-copy="[^"]*">Copy</button>', "", s)
    return s


def plain(s):
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


CHAPTERS = []
for c in _RAW["CHAPTERS"]:
    c = dict(c)
    for k in ("intro", "outro"):
        if c.get(k):
            c[k] = _fix_links(c[k])
    if c.get("sections"):
        c["sections"] = [{"h": s["h"], "html": _fix_links(s["html"])} for s in c["sections"]]
    if c.get("faqs"):
        c["faqs"] = [{**q, "a": _fix_links(q["a"])} for q in c["faqs"]]
    CHAPTERS.append(c)
CHAPTER_BY_ID = {c["id"]: c for c in CHAPTERS}

TIPS = _RAW["TIPS"]
RESOURCES = _RAW["RESOURCES"]
WB_INTRO = _RAW["WB_INTRO"]
WB_GROUPS = _RAW["WB_GROUPS"]
CHECKLISTS = _RAW["CHECK"]
POLLS = [{k: v for k, v in p.items() if k != "base"} for p in _RAW["POLLS"]]
FORMS = _RAW["FORMS"]
# Stage-based forms stop showing after this date (YYYY-MM-DD). Always-on forms are not listed.
FORM_CLOSES = {"prearrival": "2027-01-25"}
SAMPLE_NOTES = _RAW["SAMPLE_NOTES"]
PHOTOS = _RAW["PHOTOS"]
EDMS = _RAW["EDMS"]

# ---- stages (PS moves students from one to the next on the Staff page) ----
STAGE_NAMES = [s["name"] for s in _RAW["STAGES"]]

# ---- starting samples for staff-editable content ----
DEFAULT_EVENTS = [{"date": e["date"], "label": e.get("label", ""), "title": e["title"], "link": e.get("go", "")}
                  for e in _RAW["EVENTS"]]
DEFAULT_ANNOUNCEMENTS = [{"date": a["date"], "title": a["title"], "body": a["body"], "link": a.get("go", ""),
                          "pinned": "yes" if a.get("pinned") else "no", "stages": ""} for a in _RAW["ANNS"]]
# Nudges show on Home until the student ticks the linked checklist item.
DEFAULT_NUDGES = [
    {"message": "Submit your SG Arrival Card before you fly. It's free and only takes a few minutes.", "item_id": "f2",
     "stages": "Pre-Arrival", "active": "yes"},
    {"message": "Check your passport is valid for at least 6 more months.", "item_id": "f1",
     "stages": "Pre-Arrival", "active": "yes"},
    {"message": "Activate your eSIM, then remember to top up every 30 days.", "item_id": "w1",
     "stages": "Arrival, First Weeks", "active": "yes"},
]
CHECK_ITEMS = {it["id"]: it["t"] for lst in _RAW["CHECK"] for it in lst["items"]}

# Rotating welcome on the sign-in page: English, then the ASEAN languages.
WELCOMES = ["Welcome", "Selamat datang", "Chào mừng", "Maligayang pagdating", "ยินดีต้อนรับ",
            "សូមស្វាគមន៍", "ຍິນດີຕ້ອນຮັບ", "ကြိုဆိုပါတယ်", "Bemvindu", "欢迎"]

# ---- search keywords: common words students type, and where they should land ----
# Each entry: (words that trigger it, label shown, target). Target is ("guide", chapter, faq number or None) or ("page", name).
KEYWORDS = [
    (("sim", "esim", "phone", "mobile", "number", "top up", "topup", "data"), "Mobile phone line and eSIM", ("guide", "phone-line", None)),
    (("luggage", "bag", "baggage", "pack", "packing", "bring", "suitcase"), "Packing list", ("guide", "packing", None)),
    (("money", "cash", "allowance", "sgd", "700", "bank"), "How much money to bring", ("guide", "faq-arrival", 5)),
    (("bank", "account"), "Opening a bank account", ("guide", "admin-matters", None)),
    (("arrival card", "sgac", "arrival", "immigration", "airport", "customs"), "Arrival and immigration", ("guide", "arrival", None)),
    (("pick up", "pickup", "airport", "transport", "meet"), "Will someone meet me at the airport?", ("guide", "faq-arrival", 0)),
    (("passport", "expire", "renew"), "Passport validity", ("guide", "faq-arrival", 6)),
    (("student's pass", "student pass", "pass", "visa", "ipa", "in-principle"), "Student's Pass", ("guide", "admin-matters", None)),
    (("stay out", "stayout", "parents", "visit", "relatives"), "Staying out with parents", ("guide", "faq-leave", 1)),
    (("go home", "holiday", "vacation", "leave", "return home"), "Going home and leave", ("guide", "faq-leave", 2)),
    (("hostel", "room", "roommate", "curtain", "wifi", "wi-fi"), "Hostel living", ("guide", "faq-school", 3)),
    (("aircon", "air-con", "air con", "fan", "hot"), "Air-conditioning in hostel rooms", ("guide", "faq-school", 9)),
    (("food", "meal", "breakfast", "dinner", "allergy", "allergies", "halal", "diet"), "Food and dietary needs", ("guide", "faq-school", 10)),
    (("sick", "doctor", "clinic", "medicine", "medication", "unwell", "fever"), "What if I fall sick?", ("guide", "faq-school", 11)),
    (("mtl", "mother tongue", "language", "chinese", "malay", "tamil"), "Mother Tongue Language", ("guide", "faq-school", 5)),
    (("laptop", "tablet", "pld", "device", "ipad"), "Laptop or tablet for school (PLD)", ("guide", "faq-school", 6)),
    (("ebs", "english", "bridging"), "English Bridging Support", ("guide", "faq-school", 4)),
    (("school", "change school", "posting"), "School and hostel posting", ("guide", "admin-matters", None)),
    (("uniform", "shoes", "white shoes", "stationery"), "Items for school", ("guide", "packing", None)),
    (("photo", "picture", "passport photo"), "Passport-sized photo rules", ("guide", "packing", None)),
    (("emergency", "police", "ambulance", "helpline", "999", "995"), "Emergency numbers", ("guide", "useful-info", None)),
    (("scam", "safe", "safety", "steal"), "Safety and scams", ("guide", "useful-info", None)),
    (("mrt", "bus", "transport", "taxi", "travel"), "Getting around Singapore", ("guide", "useful-info", None)),
    (("singlish", "lah"), "Languages and Singlish", ("guide", "useful-info", None)),
    (("stress", "sad", "lonely", "homesick", "talk", "counsel", "well-being", "wellbeing", "mental"), "Well-being and who to talk to", ("page", "wellbeing", None)),
    (("checklist", "to do", "todo", "task"), "My checklist", ("page", "checklist", None)),
    (("after jc", "university", "uni", "jc2"), "What happens after JC2?", ("guide", "faq-others", 1)),
]
SEARCH_SUGGESTIONS = ["SIM card", "Luggage", "Money", "Stay out", "Hostel", "Arrival card"]


def keyword_hits(q):
    q = (q or "").lower().strip()
    if len(q) < 2:
        return []
    out, seen = [], set()
    for words, label, target in KEYWORDS:
        if any(w in q or (len(q) >= 3 and w.startswith(q)) for w in words) and label not in seen:
            out.append((label, target))
            seen.add(label)
    return out[:4]

# ---- search index ----
INDEX = []
for c in CHAPTERS:
    for i, s in enumerate(c.get("sections") or []):
        INDEX.append({"ch": c["id"], "open": None, "where": c["title"], "head": s["h"] or c["title"], "text": plain(s["html"])})
    for i, q in enumerate(c.get("faqs") or []):
        INDEX.append({"ch": c["id"], "open": i, "where": c["title"], "head": q["q"], "text": plain(q["a"])})
INDEX.append({"ch": None, "page": "wellbeing", "open": None, "where": "Well-being", "head": "Your well-being matters!",
              "text": " ".join(WB_INTRO + TIPS + [r["h"] for r in RESOURCES])})


def search(q, limit=6):
    terms = [t for t in q.lower().split() if len(t) > 1]
    if not terms:
        return [], terms
    scored = []
    for e in INDEX:
        hay = (e["head"] + " " + e["text"]).lower()
        if all(re.search(r"\b" + re.escape(t), hay) for t in terms):
            scored.append((sum(3 if t in e["head"].lower() else 1 for t in terms), e))
    scored.sort(key=lambda x: -x[0])
    return [e for _, e in scored[:limit]], terms


def snippet(text, terms, width=140):
    low = text.lower()
    at = next((low.find(t) for t in terms if low.find(t) >= 0), 0)
    start = max(0, at - 50)
    s = ("…" if start else "") + text[start:start + width] + ("…" if start + width < len(text) else "")
    s = _html.escape(s)
    for t in terms:
        s = re.sub(r"\b(" + re.escape(_html.escape(t)) + ")", r"<mark>\1</mark>", s, flags=re.I)
    return s
