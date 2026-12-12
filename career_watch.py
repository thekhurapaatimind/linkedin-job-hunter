"""Career-page watcher: polls the top-target companies' own career endpoints and pushes a Telegram alert
the moment a matching role first appears, so the application can go in among the first few dozen.

Normal run : python career_watch.py              (state in career_state.json)
Dry check  : python career_watch.py --discover   (no state, no alerts; prints what each company resolves to)
"""
import argparse
import html
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone

import requests
from bs4 import BeautifulSoup

import notifier
from career_targets import TARGETS

STATE_FILE = os.getenv("CAREER_STATE_FILE", "career_state.json")
ALL_LOCATIONS = os.getenv("CAREER_ALL_LOCATIONS", "") == "1"  # 1 = also alert on roles outside India
MAX_ALERTS_PER_COMPANY = 6   # more than this in one run is sent as one digest message
FAIL_ALERT_AFTER = 8         # consecutive failed runs before a "source is broken" alert (about 2.5 hours)
PRUNE_AFTER_DAYS = 45
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/124.0 Safari/537.36",
    "Accept": "application/json, text/html;q=0.9, */*;q=0.8",
}

# ---------------------------------------------------------------- matching

_INCLUDE = re.compile(
    r"\b(engineer|engineering|developer|sde|swe|mts|programmer|member of technical staff|"
    r"member tech|member,? technical|senior member)\b", re.I)
_EXCLUDE = re.compile(
    r"\b(intern|internship|trainee|apprentice|manager|director|vp|head of|principal|staff|distinguished|fellow|"
    r"lead|sales|recruit\w*|support|qa|sdet|test|quality|solutions?|customer|field|hardware|mechanical|"
    r"electrical|embedded|firmware|asic|rtl|verification|scientist|researcher|designer|ux|program|account|"
    r"marketing|finance|legal|analyst|consultant|technician|network)\b", re.I)
_STRETCH = re.compile(r"\b(senior|sr\.?|iii|3|l5|p5|ic4|ic5)\b", re.I)
_INDIA = re.compile(
    r"\b(india|bengaluru|bangalore|hyderabad|pune|gurgaon|gurugram|noida|mumbai|chennai|delhi|kolkata|"
    r"ahmedabad|kochi|jaipur|indore|ncr)\b", re.I)
_PRIORITY_CITY = re.compile(r"\b(bengaluru|bangalore|hyderabad|pune|gurgaon|gurugram)\b", re.I)


def title_matches(title: str) -> bool:
    t = re.sub(r"member of technical staff", "mts", title or "", flags=re.I)
    return bool(_INCLUDE.search(t) or _INCLUDE.search(title or "")) and not _EXCLUDE.search(t)


def location_matches(location: str) -> bool:
    if ALL_LOCATIONS:
        return True
    return not location or bool(_INDIA.search(location))


def is_match(job: dict) -> bool:
    return title_matches(job.get("title", "")) and location_matches(job.get("location", ""))


def is_stretch(title: str) -> bool:
    return bool(_STRETCH.search(title or ""))


# ---------------------------------------------------------------- fetchers (each returns a list of jobs)
# A job is {"id": str, "title": str, "location": str, "url": str}.

def _get(url, **kw):
    r = requests.get(url, headers=HEADERS, timeout=25, **kw)
    r.raise_for_status()
    return r


def _post(url, payload, headers=None):
    r = requests.post(url, json=payload, headers={**HEADERS, **(headers or {})}, timeout=25)
    r.raise_for_status()
    return r


def fetch_greenhouse(slug):
    data = _get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs").json()
    return [{"id": str(j["id"]), "title": j.get("title", ""), "location": (j.get("location") or {}).get("name", ""),
             "url": j.get("absolute_url", "")} for j in data.get("jobs", [])]


def fetch_lever(slug):
    data = _get(f"https://api.lever.co/v0/postings/{slug}?mode=json").json()
    return [{"id": j["id"], "title": j.get("text", ""), "location": (j.get("categories") or {}).get("location") or "",
             "url": j.get("hostedUrl", "")} for j in data]


def fetch_ashby(slug):
    data = _get(f"https://api.ashbyhq.com/posting-api/job-board/{slug}").json()
    out = []
    for j in data.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location") or ""] + [s.get("location", "") if isinstance(s, dict) else str(s)
                                            for s in j.get("secondaryLocations") or []]
        out.append({"id": str(j["id"]), "title": j.get("title", ""), "location": "; ".join(l for l in locs if l),
                    "url": j.get("jobUrl", "")})
    return out


def fetch_workday(spec):
    tenant, host, site = spec.split("|")
    base = f"https://{tenant}.{host}.myworkdayjobs.com"
    out = []
    for offset in range(0, 200, 20):
        data = _post(f"{base}/wday/cxs/{tenant}/{site}/jobs",
                     {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": "engineer"}).json()
        posts = data.get("jobPostings", [])
        for j in posts:
            path = j.get("externalPath", "")
            out.append({"id": path, "title": j.get("title", ""), "location": j.get("locationsText", ""),
                        "url": f"{base}/{site}{path}"})
        if len(posts) < 20:
            break
    return out


def fetch_atlassian(_):
    data = _get("https://www.atlassian.com/endpoint/careers/listings").json()
    items = data if isinstance(data, list) else data.get("listings", [])
    return [{"id": str(j.get("id")), "title": j.get("title", ""),
             "location": "; ".join(j.get("locations") or []) if isinstance(j.get("locations"), list)
             else str(j.get("locations") or ""),
             "url": j.get("applyUrl") or f"https://www.atlassian.com/company/careers/details/{j.get('id')}"}
            for j in items if j.get("id")]


def fetch_microsoft(_):
    out = []
    for page in (1, 2, 3):
        url = ("https://gcsservices.careers.microsoft.com/search/api/v1/search?lc=India&l=en_us&flt=true"
               f"&q=software%20engineer&o=Recent&pgSz=20&pg={page}")
        jobs = (((_get(url).json().get("operationResult") or {}).get("result") or {}).get("jobs")) or []
        for j in jobs:
            locs = (j.get("properties") or {}).get("locations") or []
            out.append({"id": str(j["jobId"]), "title": j.get("title", ""),
                        "location": "; ".join(locs) if isinstance(locs, list) else str(locs),
                        "url": f"https://jobs.careers.microsoft.com/global/en/job/{j['jobId']}"})
        if len(jobs) < 20:
            break
    return out


def fetch_uber(_):
    out = []
    for page in range(0, 4):
        data = _post("https://www.uber.com/api/loadSearchJobsResults?localeCode=en",
                     {"params": {"location": [{"country": "IND"}], "department": ["Engineering"]},
                      "page": page, "limit": 50},
                     headers={"x-csrf-token": "x", "x-uber-xhr": "true"}).json()
        results = ((data.get("data") or {}).get("results")) or []
        for j in results:
            loc = j.get("location") or {}
            out.append({"id": str(j["id"]), "title": j.get("title", ""),
                        "location": ", ".join(p for p in (loc.get("city"), loc.get("country")) if p),
                        "url": f"https://www.uber.com/global/en/careers/list/{j['id']}/"})
        if len(results) < 50:
            break
    return out


def fetch_google(_):
    out, seen = [], set()
    for q in ("software engineer", "backend", "software developer"):
        page = _get("https://www.google.com/about/careers/applications/jobs/results/",
                    params={"location": "India", "q": q, "sort_by": "date"}).text
        for m in re.finditer(r'jobs/results/(\d+)-([a-z0-9\-]+)', page):
            jid, slug = m.group(1), m.group(2)
            if jid in seen:
                continue
            seen.add(jid)
            out.append({"id": jid, "title": slug.replace("-", " ").title(), "location": "India",
                        "url": f"https://www.google.com/about/careers/applications/jobs/results/{jid}-{slug}"})
    return out


def fetch_deshaw(_):
    soup = BeautifulSoup(_get("https://www.deshawindia.com/careers").text, "html.parser")
    out, seen = [], set()
    for a in soup.select('a[href*="/careers/"]'):
        href = a.get("href", "")
        m = re.search(r"/careers/([a-z0-9\-]+-\d+)$", href.split("?")[0])
        if not m or m.group(1) in seen:
            continue
        seen.add(m.group(1))
        title = a.get_text(" ", strip=True) or m.group(1).rsplit("-", 1)[0].replace("-", " ").title()
        url = href if href.startswith("http") else "https://www.deshawindia.com" + href
        out.append({"id": m.group(1), "title": title, "location": "India (Hyderabad/Bengaluru/Gurugram)", "url": url})
    return out


def _parse_linkedin_cards(markup, company_filter=None):
    soup = BeautifulSoup(markup, "html.parser")
    out = []
    for li in soup.select("li"):
        a = li.select_one("a.base-card__full-link") or li.select_one("a[href*='/jobs/view/']")
        title = li.select_one(".base-search-card__title")
        if not a or not title:
            continue
        comp = li.select_one(".base-search-card__subtitle")
        comp_text = comp.get_text(" ", strip=True) if comp else ""
        if company_filter and company_filter.lower().split()[0] not in comp_text.lower():
            continue
        loc = li.select_one(".job-search-card__location")
        url = a.get("href", "").split("?")[0]
        m = re.search(r"(\d{6,})$", url)
        out.append({"id": m.group(1) if m else url, "title": title.get_text(" ", strip=True),
                    "location": loc.get_text(" ", strip=True) if loc else "", "url": url})
    return out


def fetch_linkedin(company_id):
    url = ("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
           f"?keywords=software%20engineer&location=India&f_C={company_id}&f_TPR=r86400&sortBy=DD&start=0")
    return _parse_linkedin_cards(_get(url).text)


def fetch_linkedin_kw(company):
    url = ("https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
           f"?keywords={requests.utils.quote('software engineer ' + company)}&location=India"
           "&f_TPR=r86400&sortBy=DD&start=0")
    return _parse_linkedin_cards(_get(url).text, company_filter=company)


FETCHERS = {"greenhouse": fetch_greenhouse, "lever": fetch_lever, "ashby": fetch_ashby, "workday": fetch_workday,
            "atlassian": fetch_atlassian, "microsoft": fetch_microsoft, "uber": fetch_uber, "google": fetch_google,
            "deshaw": fetch_deshaw, "linkedin": fetch_linkedin, "linkedin_kw": fetch_linkedin_kw}
# LinkedIn sources legitimately return zero jobs for a quiet day, so zero is not proof of a wrong source.
EMPTY_OK = {"linkedin", "linkedin_kw"}


def fetch(kind, arg):
    return FETCHERS[kind](arg)


# ---------------------------------------------------------------- state

def load_state(path=STATE_FILE):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"companies": {}}


def save_state(state, path=STATE_FILE):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True)


def _now():
    return datetime.now(timezone.utc)


def _prune(seen, current_ids):
    cutoff = (_now() - timedelta(days=PRUNE_AFTER_DAYS)).isoformat()
    return {i: ts for i, ts in seen.items() if i in current_ids or ts >= cutoff}


# ---------------------------------------------------------------- messages

def _e(s):
    return html.escape(str(s or ""), quote=True)


def format_alert(company, job):
    stretch = "\n⚠️ Senior-level: a stretch for your experience, ask for a referral first" if is_stretch(job["title"]) else ""
    pin = "⭐ " if _PRIORITY_CITY.search(job.get("location", "")) else ""
    return (f"⚡ <b>NEW at {_e(company)}</b> (just detected, apply now)\n"
            f"💼 {_e(job['title'])}\n📍 {pin}{_e(job.get('location') or 'location not listed')}{stretch}\n"
            f'🔗 <a href="{_e(job["url"])}">Open and apply</a>')


def format_digest(company, jobs, heading):
    lines = [f"📋 <b>{_e(company)}</b> {heading} ({len(jobs)})"]
    for j in jobs[:15]:
        lines.append(f'• <a href="{_e(j["url"])}">{_e(j["title"])}</a> - {_e(j.get("location") or "n/a")}')
    if len(jobs) > 15:
        lines.append(f"…and {len(jobs) - 15} more")
    return "\n".join(lines)[:4000]


# ---------------------------------------------------------------- resolve + run

def resolve(target, state_entry):
    """Return (source_spec, jobs). Tries the remembered source first, then the candidates in order."""
    order = list(target["sources"])
    remembered = state_entry.get("source")
    if remembered and tuple(remembered) in order:
        order.remove(tuple(remembered))
        order.insert(0, tuple(remembered))
    last_exc = None
    for kind, arg in order:
        try:
            jobs = fetch(kind, arg)
        except Exception as exc:  # 404 for a wrong slug, network error, bad JSON
            last_exc = exc
            continue
        if jobs or kind in EMPTY_OK:
            return (kind, arg), jobs
    raise RuntimeError(f"no working source ({last_exc})")


def process_company(target, state, send=notifier.send_text, now=None):
    """Runs one company. Returns a short status string for the run log."""
    name = target["name"]
    entry = state["companies"].setdefault(name, {"seen": {}, "fails": 0})
    try:
        source, jobs = resolve(target, entry)
    except Exception as exc:
        entry["fails"] = entry.get("fails", 0) + 1
        if entry["fails"] == FAIL_ALERT_AFTER:
            send(f"⚠️ Career watcher cannot reach <b>{_e(name)}</b> ({_e(exc)}). It is not being monitored.")
        return f"{name}: FAILED ({exc})"
    entry["fails"] = 0
    entry["source"] = list(source)
    ts = (now or _now()).isoformat()
    seen = entry["seen"]
    baseline = not entry.get("initialized")
    new = [j for j in jobs if j["id"] not in seen]
    new_match = [j for j in new if is_match(j)]

    if baseline:
        ok = True
        matching = [j for j in jobs if is_match(j)]
        if matching:
            ok = send(format_digest(name, matching, "currently open (baseline)"))
        if ok:
            entry["initialized"] = True
            for j in jobs:
                seen[j["id"]] = ts
        return f"{name}: baseline via {source[0]}, {len(jobs)} jobs, {len(matching)} matching"

    delivered = []
    if len(new_match) > MAX_ALERTS_PER_COMPANY:
        if send(format_digest(name, new_match, "NEW roles")):
            delivered = new_match
    else:
        for j in new_match:
            if send(format_alert(name, j)):
                delivered.append(j)
    delivered_ids = {j["id"] for j in delivered}
    for j in new:
        # A matching job whose alert failed stays unseen so the next run retries it.
        if j["id"] in delivered_ids or not is_match(j):
            seen[j["id"]] = ts
    entry["seen"] = _prune(seen, {j["id"] for j in jobs})
    return f"{name}: {source[0]}, {len(jobs)} jobs, {len(new)} new, {len(delivered)} alerted"


def run(only=None):
    state = load_state()
    log = []
    for target in TARGETS:
        if only and target["name"].lower() not in only:
            continue
        log.append(process_company(target, state))
        time.sleep(0.5)
    save_state(state)
    return log


def discover(only=None):
    print(f"{'company':16} {'source':26} {'jobs':>5} {'match':>6}  sample matching titles")
    for target in TARGETS:
        if only and target["name"].lower() not in only:
            continue
        for kind, arg in target["sources"]:
            try:
                jobs = fetch(kind, arg)
                status = "ok"
            except Exception as exc:
                jobs, status = [], f"ERR {type(exc).__name__}: {str(exc)[:60]}"
            matching = [j for j in jobs if is_match(j)]
            sample = " | ".join(f"{j['title']} [{j['location'][:25]}]" for j in matching[:3])
            print(f"{target['name']:16} {kind + ':' + arg:26} {len(jobs):>5} {len(matching):>6}  {status if status != 'ok' else sample}")
            if jobs:
                break
        time.sleep(0.5)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--discover", action="store_true", help="probe sources, print results, change nothing")
    ap.add_argument("--only", default="", help="comma-separated company names")
    args = ap.parse_args(argv)
    only = {c.strip().lower() for c in args.only.split(",") if c.strip()} or None
    if args.discover:
        discover(only)
        return 0
    log = run(only)
    print("\n".join(log))
    summary = os.getenv("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### Career watch\n" + "\n".join(f"- {l}" for l in log) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
