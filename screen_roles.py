"""Temporary: fetch each matching job's description and report the minimum years of experience it asks for."""
import html, re, time
import requests
import career_watch as cw
from career_targets import TARGETS

H = cw.HEADERS
YEARS = re.compile(r"(\d{1,2})\s*(?:\+|plus)?\s*(?:-|–|to)?\s*(\d{1,2})?\s*\+?\s*(?:years|yrs)", re.I)

def min_years(text):
    text = re.sub(r"<[^>]+>", " ", html.unescape(html.unescape(text or "")))
    vals = []
    for m in YEARS.finditer(text):
        ctx = text[max(0, m.start() - 80): m.end() + 80].lower()
        if "experience" in ctx or "exp" in ctx:
            n = int(m.group(1))
            if n <= 20:
                vals.append(n)
    return (min(vals) if vals else None)

def detail_greenhouse(slug, jid):
    return requests.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{jid}", headers=H, timeout=25).json().get("content", "")

for t in TARGETS:
    for kind, arg in t["sources"]:
        try:
            jobs = cw.fetch(kind, arg)
        except Exception:
            continue
        if not jobs:
            continue
        texts = {}
        if kind == "ashby":
            data = requests.get(f"https://api.ashbyhq.com/posting-api/job-board/{arg}", headers=H, timeout=25).json()
            texts = {str(j["id"]): j.get("descriptionPlain") or j.get("descriptionHtml") or "" for j in data.get("jobs", [])}
        for j in jobs:
            if not cw.is_match(j):
                continue
            try:
                if kind == "greenhouse":
                    txt = detail_greenhouse(arg, j["id"]); time.sleep(0.25)
                elif kind == "ashby":
                    txt = texts.get(j["id"], "")
                else:
                    txt = ""
            except Exception:
                txt = ""
            y = min_years(txt) if txt else None
            print(f"ROW|{t['name']}|{j['title']}|{j['location'][:30]}|{y}|{j['url']}")
        break
