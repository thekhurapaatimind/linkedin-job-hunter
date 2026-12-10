import re
import time
from typing import Dict, List, Optional

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}
SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"

_ID_FROM_URN = re.compile(r"jobPosting:(\d+)")
_ID_FROM_URL = re.compile(r"(\d{6,})(?:[/?#]|$)")

_session: Optional[requests.Session] = None


def get_session() -> requests.Session:
    """One shared session with retries/backoff for 429 and 5xx (LinkedIn throttles datacenter IPs)."""
    global _session
    if _session is None:
        s = requests.Session()
        retry = Retry(
            total=3, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504),
            allowed_methods=("GET",), respect_retry_after_header=True,
        )
        s.mount("https://", HTTPAdapter(max_retries=retry))
        s.headers.update(HEADERS)
        _session = s
    return _session


def extract_job_id(card, raw_url: str) -> str:
    """Prefer the card's data-entity-urn; fall back to the trailing number in the URL.

    The old `raw_url.split("-")[-1]` returned the WHOLE url when the link had no slug
    (/jobs/view/4473206111), which then broke the description request.
    """
    for el in (card, card.find(attrs={"data-entity-urn": True}) if hasattr(card, "find") else None):
        if el is not None:
            urn = el.get("data-entity-urn", "") if hasattr(el, "get") else ""
            m = _ID_FROM_URN.search(urn or "")
            if m:
                return m.group(1)
    m = _ID_FROM_URL.search(raw_url.split("?")[0])
    return m.group(1) if m else ""


def parse_listings(html: str) -> List[Dict]:
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for card in soup.find_all("li"):
        link_elem = card.find("a", class_="base-card__full-link")
        title_elem = card.find("h3", class_="base-search-card__title")
        company_elem = card.find("h4", class_="base-search-card__subtitle")
        location_elem = card.find("span", class_="job-search-card__location")
        date_elem = card.find("time")

        if not (link_elem and title_elem and company_elem):
            continue

        raw_url = link_elem.get("href", "").split("?")[0]
        job_id = extract_job_id(card, raw_url)
        if not job_id:
            continue

        jobs.append({
            "job_id": job_id,
            "title": title_elem.get_text(strip=True),
            "company": company_elem.get_text(strip=True),
            "location": location_elem.get_text(strip=True) if location_elem else "",
            "apply_url": raw_url,
            "posted_at": (date_elem.get("datetime", "") if date_elem else ""),
        })
    return jobs


def fetch_job_listings_page(keywords: str, location: str, start: int = 0, time_window: str = "r86400") -> List[Dict]:
    """Fetch a single page of public job listings (newest first)."""
    params = {
        "keywords": keywords,
        "location": location,
        "start": start,
        "f_TPR": time_window,  # r86400 = last 24 hours
        "sortBy": "DD",
    }
    try:
        resp = get_session().get(SEARCH_URL, params=params, timeout=15)
    except requests.RequestException as exc:
        print(f"[Extractor] Request failed for '{keywords}' start={start}: {exc}")
        return []

    if resp.status_code != 200:
        # Not silent any more: a 429/999 from LinkedIn used to look like "no more listings".
        print(f"[Extractor] HTTP {resp.status_code} for '{keywords}' start={start}"
              f"{' (LinkedIn is throttling this IP)' if resp.status_code in (429, 999) else ''}")
        return []
    return parse_listings(resp.text)


def fetch_all_job_listings(keywords: str, location: str, pages: int = 3, seen_ids: Optional[set] = None) -> List[Dict]:
    """Crawl multiple pages (25 jobs per page) and deduplicate (optionally against seen_ids)."""
    all_jobs: List[Dict] = []
    seen = seen_ids if seen_ids is not None else set()

    for page in range(pages):
        start = page * 25
        print(f"Fetching '{keywords}' page {page + 1}/{pages} (start index {start})...")
        listings = fetch_job_listings_page(keywords=keywords, location=location, start=start)

        if not listings:
            print("No more listings found on this page.")
            break

        for job in listings:
            if job["job_id"] not in seen:
                seen.add(job["job_id"])
                all_jobs.append(job)

        time.sleep(2)  # respectful delay between page fetches

    return all_jobs


def parse_job_detail(html: str) -> Dict:
    soup = BeautifulSoup(html, "html.parser")
    desc_elem = soup.find("div", class_="show-more-less-html__markup")
    text = soup.get_text(" ", strip=True).lower()
    closed = bool(soup.find(class_="closed-job")) or "no longer accepting applications" in text
    return {
        "description": desc_elem.get_text(separator="\n", strip=True) if desc_elem else "",
        "closed": closed,
    }


def fetch_job_detail(job_id: str) -> Optional[Dict]:
    """{description, closed} or None if the request failed (so the caller can retry later)."""
    try:
        resp = get_session().get(DETAIL_URL.format(job_id=job_id), timeout=15)
    except requests.RequestException as exc:
        print(f"[Extractor] Detail request failed for {job_id}: {exc}")
        return None
    if resp.status_code != 200:
        print(f"[Extractor] HTTP {resp.status_code} fetching description for {job_id}")
        return None
    return parse_job_detail(resp.text)


def fetch_job_description(job_id: str) -> str:
    """Backwards-compatible helper: description text, or '' on failure."""
    detail = fetch_job_detail(job_id)
    return detail["description"] if detail else ""
