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
import tracker
from career_targets import TARGETS

STATE_FILE = os.getenv("CAREER_STATE_FILE", "career_state.json")
ALL_LOCATIONS = os.getenv("CAREER_ALL_LOCATIONS", "") == "1"  # 1 = also alert on roles outside India
ALERT_ALL_CITIES = os.getenv("CAREER_ALERT_ALL_CITIES", "") == "1"  # 1 = Telegram alerts for every Indian city, not just Bengaluru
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
    r"electrical|embedded|firmware|asic|rtl|verification|silicon|vlsi|physical design|scientist|researcher|designer|ux|program|account|"
    r"marketing|finance|legal|analyst|consultant|technician|network)\b", re.I)
_STRETCH = re.compile(r"\b(senior|sr\.?|iii|3|l5|p5|ic4|ic5)\b", re.I)
_INDIA = re.compile(
    r"\b(india|bengaluru|bangalore|hyderabad|pune|gurgaon|gurugram|noida|mumbai|chennai|delhi|kolkata|"
    r"ahmedabad|kochi|jaipur|indore|ncr)\b", re.I)
_PRIORITY_CITY = re.compile(r"\b(bengaluru|bangalore|hyderabad|pune|gurgaon|gurugram)\b", re.I)


def title_matches(title: str) -> bool:
    t = re.sub(r"member of technical staff", "mts", title or "", flags=re.I)
    if re.search(r"\bmember\b", t, re.I):
        # D. E. Shaw posts "Senior Member, Tech or Lead Tech": the Member grade is the one that fits
        t = re.sub(r"\b(lead|principal)\b", "", t, flags=re.I)
    return bool(_INCLUDE.search(t) or _INCLUDE.search(title or "")) and not _EXCLUDE.search(t)


def location_matches(location: str) -> bool:
    if ALL_LOCATIONS:
        return True
    return not location or bool(_INDIA.search(location)) or bool(re.search(r"\b\d+ locations?\b", location, re.I))


def is_match(job: dict) -> bool:
    return title_matches(job.get("title", "")) and location_matches(job.get("location", ""))


_ALERT_CITY = re.compile(r"\b(bengaluru|bangalore|remote)\b", re.I)


def alert_wanted(job: dict) -> bool:
    """Telegram alerts focus on Bengaluru (and remote India). Every matching role still goes to the sheet."""
    loc = job.get("location", "")
    return ALERT_ALL_CITIES or not loc or bool(_ALERT_CITY.search(loc)) or bool(re.search(r"\b\d+ locations?\b", loc, re.I))


def is_stretch(title: str) -> bool:
    return bool(_STRETCH.search(title or ""))


# ---------------------------------------------------------------- fetchers (each returns a list of jobs)
# A job is {"id": str, "title": str, "location": str, "url": str}.

def _get(url, headers=None, **kw):
    for attempt in range(4):
        r = requests.get(url, headers={**HEADERS, **(headers or {})}, timeout=25, **kw)
        if r.status_code in (429, 500, 502, 503) and attempt < 3:
            time.sleep(3 * (attempt + 1))
            continue
        r.raise_for_status()
        return r


def _post(url, payload, headers=None):
    r = requests.post(url, json=payload, headers={**HEADERS, **(headers or {})}, timeout=25)
    r.raise_for_status()
    return r


def fetch_greenhouse(slug):
    try:
        data = _get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs").json()
    except requests.HTTPError as exc:
        if exc.response is not None and exc.response.status_code == 404:
            return _greenhouse_html(slug)  # some boards only render on job-boards.greenhouse.io
        raise
    return [{"id": str(j["id"]), "title": j.get("title", ""), "location": (j.get("location") or {}).get("name", ""),
             "url": j.get("absolute_url", "")} for j in data.get("jobs", [])]


def _greenhouse_html(slug):
    out, seen = [], set()
    for page in range(1, 16):
        soup = BeautifulSoup(_get(f"https://job-boards.greenhouse.io/{slug}", params={"page": page}).text, "html.parser")
        added = 0
        for a in soup.select('a[href*="/jobs/"]'):
            m = re.search(r"/jobs/(\d+)", a.get("href", ""))
            if not m or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            ps = [p.get_text(" ", strip=True) for p in a.find_all("p")]
            out.append({"id": m.group(1), "title": ps[0] if ps else a.get_text(" ", strip=True),
                        "location": ps[1] if len(ps) > 1 else "", "url": a["href"]})
            added += 1
        if not added:
            break
    return out


def fetch_jobvite(slug):
    soup = BeautifulSoup(_get(f"https://jobs.jobvite.com/{slug}/jobs").text, "html.parser")
    out, seen = [], set()
    for a in soup.select(f'a[href*="/{slug}/job/"]'):
        href = a["href"].split("?")[0]
        if href in seen:
            continue
        seen.add(href)
        row = a.find_parent("tr")
        loc = row.select_one(".jv-job-list-location") if row else None
        out.append({"id": href.rsplit("/", 1)[-1], "title": a.get_text(" ", strip=True),
                    "location": loc.get_text(" ", strip=True) if loc else "",
                    "url": href if href.startswith("http") else "https://jobs.jobvite.com" + href})
    return out


def fetch_rippling(slug):
    data = _get(f"https://api.rippling.com/platform/api/ats/v1/board/{slug}/jobs").json()
    items = data if isinstance(data, list) else data.get("jobs") or data.get("results") or []
    out = []
    for j in items:
        loc = j.get("workLocation") or j.get("location") or ""
        if isinstance(loc, dict):
            loc = loc.get("label") or loc.get("name") or ""
        jid = str(j.get("uuid") or j.get("id") or j.get("url"))
        out.append({"id": jid, "title": j.get("name") or j.get("title") or "", "location": str(loc),
                    "url": j.get("url") or f"https://ats.rippling.com/{slug}/jobs/{jid}"})
    return out


def fetch_eightfold(spec):
    host, domain, location = spec.split("|")
    out = []
    for start in range(0, 40, 10):  # newest first; 4 gentle pages are enough to catch new postings
        if start:
            time.sleep(2)
        data = _get(f"https://{host}/api/pcsx/search", params={
            "domain": domain, "query": "software engineer", "location": location, "start": start,
            "sort_by": "timestamp"},
            headers={"Referer": f"https://{host}/careers", "Accept-Language": "en-US,en;q=0.9",
                     "Accept": "application/json"}).json()
        positions = ((data.get("data") or {}).get("positions")) or []
        for j in positions:
            locs = j.get("locations") or []
            out.append({"id": str(j["id"]), "title": j.get("name", ""),
                        "location": "; ".join(locs) if isinstance(locs, list) else str(locs),
                        "url": f"https://{host}{j.get('positionUrl') or '/careers/job/' + str(j['id'])}"})
        if len(positions) < 10:
            break
    return out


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
        raw = re.sub(r"^icon\s+", "", a.get_text(" ", strip=True))
        title = raw.split(" : ")[0].strip() or m.group(1).rsplit("-", 1)[0].replace("-", " ").title()
        url = href if href.startswith("http") else "https://www.deshawindia.com" + href
        out.append({"id": m.group(1), "title": title, "location": "India (Hyderabad/Bengaluru/Gurugram)", "url": url})
    return out


FETCHERS = {"greenhouse": fetch_greenhouse, "lever": fetch_lever, "ashby": fetch_ashby, "workday": fetch_workday,
            "atlassian": fetch_atlassian, "microsoft": fetch_microsoft, "uber": fetch_uber, "google": fetch_google,
            "deshaw": fetch_deshaw, "jobvite": fetch_jobvite, "rippling": fetch_rippling,
            "eightfold": fetch_eightfold}


def fetch(kind, arg):
    jobs = FETCHERS[kind](arg)
    for j in jobs:
        j["title"] = " ".join(str(j.get("title", "")).split())
        j["location"] = " ".join(str(j.get("location", "")).split())
    return jobs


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
    errors = []
    for kind, arg in order:
        try:
            jobs = fetch(kind, arg)
        except Exception as exc:  # 404 for a wrong slug, network error, bad JSON
            errors.append(f"{kind}: {type(exc).__name__} {str(exc)[:80]}")
            continue
        if jobs:
            return (kind, arg), jobs
        errors.append(f"{kind}: returned 0 jobs")
    raise RuntimeError("no working source - " + "; ".join(errors))


def process_company(target, state, send=notifier.send_text, now=None):
    """Runs one company. Returns a short status string for the run log."""
    name = target["name"]
    if not target["sources"]:
        return f"{name}: NOT MONITORED (no public career feed configured)"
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
    tracker.stage(name, source, [j for j in jobs if is_match(j)])
    new = [j for j in jobs if j["id"] not in seen]
    new_match = [j for j in new if is_match(j) and alert_wanted(j)]

    if baseline:
        ok = True
        matching = [j for j in jobs if is_match(j) and alert_wanted(j)]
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
        if j["id"] in delivered_ids or not is_match(j) or not alert_wanted(j):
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
    try:
        log.extend(tracker.flush())
    except Exception as exc:  # the sheet must never block alerts or state
        log.append(f"tracker: FAILED ({exc})")
    return log


def discover(only=None, verbose=False):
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
            if verbose:
                for j in jobs:
                    print(f"    - {j['title']} [{j['location']}] match={is_match(j)}")
            if jobs:
                break
        time.sleep(0.5)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--discover", action="store_true", help="probe sources, print results, change nothing")
    ap.add_argument("--verbose", action="store_true", help="with --discover, list every job and its match result")
    ap.add_argument("--only", default="", help="comma-separated company names")
    args = ap.parse_args(argv)
    only = {c.strip().lower() for c in args.only.split(",") if c.strip()} or None
    if args.discover:
        discover(only, args.verbose)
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
