"""LinkedIn's public (guest) job search: listings and job descriptions, no login."""
from __future__ import annotations

import re
import time
from typing import Callable, Iterable, List, Optional

import requests
from bs4 import BeautifulSoup

from jobhunter.core.http import HttpClient
from jobhunter.core.models import JobDetail, JobPosting

SEARCH_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
DETAIL_URL = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}"
PAGE_SIZE = 25

_ID_FROM_URN = re.compile(r"jobPosting:(\d+)")
_ID_FROM_URL = re.compile(r"(\d{6,})(?:[/?#]|$)")


def extract_job_id(card, raw_url: str) -> str:
    """Prefer the card's data-entity-urn; fall back to the trailing number of the URL (works without a slug)."""
    for el in (card, card.find(attrs={"data-entity-urn": True}) if hasattr(card, "find") else None):
        urn = el.get("data-entity-urn", "") if el is not None and hasattr(el, "get") else ""
        m = _ID_FROM_URN.search(urn or "")
        if m:
            return m.group(1)
    m = _ID_FROM_URL.search(raw_url.split("?")[0])
    return m.group(1) if m else ""


def parse_listings(html: str) -> List[JobPosting]:
    jobs = []
    for card in BeautifulSoup(html, "html.parser").find_all("li"):
        link = card.find("a", class_="base-card__full-link")
        title = card.find("h3", class_="base-search-card__title")
        company = card.find("h4", class_="base-search-card__subtitle")
        if not (link and title and company):
            continue
        url = link.get("href", "").split("?")[0]
        job_id = extract_job_id(card, url)
        if not job_id:
            continue
        location = card.find("span", class_="job-search-card__location")
        posted = card.find("time")
        jobs.append(JobPosting(job_id=job_id, title=title.get_text(strip=True), company=company.get_text(strip=True),
                               location=location.get_text(strip=True) if location else "", apply_url=url,
                               posted_at=posted.get("datetime", "") if posted else ""))
    return jobs


def parse_job_detail(html: str) -> JobDetail:
    soup = BeautifulSoup(html, "html.parser")
    desc = soup.find("div", class_="show-more-less-html__markup")
    closed = bool(soup.find(class_="closed-job")) or "no longer accepting applications" in soup.get_text(" ").lower()
    return JobDetail(description=desc.get_text(separator="\n", strip=True) if desc else "", closed=closed)


class LinkedInJobBoard:
    def __init__(self, http: HttpClient, page_delay: float = 2.0, sleep: Callable[[float], None] = time.sleep):
        self.http = http
        self.page_delay = page_delay
        self._sleep = sleep

    def search_page(self, keywords: str, location: str, start: int = 0, window: str = "r86400") -> List[JobPosting]:
        """One page of listings, newest first (``r86400`` = posted in the last 24 hours)."""
        params = {"keywords": keywords, "location": location, "start": start, "f_TPR": window, "sortBy": "DD"}
        try:
            resp = self.http.get(SEARCH_URL, params=params, timeout=15)
        except requests.RequestException as exc:
            print(f"[LinkedIn] request failed for '{keywords}' start={start}: {exc}")
            return []
        if resp.status_code != 200:
            hint = " (LinkedIn is throttling this IP)" if resp.status_code in (429, 999) else ""
            print(f"[LinkedIn] HTTP {resp.status_code} for '{keywords}' start={start}{hint}")
            return []
        return parse_listings(resp.text)

    def search(self, queries: Iterable[str], location: str, pages: int) -> List[JobPosting]:
        """All queries, ``pages`` pages each, de-duplicated by job id."""
        seen, out = set(), []
        for query in queries:
            for page in range(pages):
                listings = self.search_page(query, location, start=page * PAGE_SIZE)
                if not listings:
                    break
                for job in listings:
                    if job.job_id not in seen:
                        seen.add(job.job_id)
                        out.append(job)
                self._sleep(self.page_delay)
        return out

    def detail(self, job_id: str) -> Optional[JobDetail]:
        """Description and closed flag, or None if the request failed (so the job is retried later)."""
        try:
            resp = self.http.get(DETAIL_URL.format(job_id=job_id), timeout=15)
        except requests.RequestException as exc:
            print(f"[LinkedIn] detail request failed for {job_id}: {exc}")
            return None
        if resp.status_code != 200:
            print(f"[LinkedIn] HTTP {resp.status_code} fetching description for {job_id}")
            return None
        return parse_job_detail(resp.text)
