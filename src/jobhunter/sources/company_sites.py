"""Company-specific career endpoints (no shared ATS). The argument is unused."""
from __future__ import annotations

import re
from typing import List

from bs4 import BeautifulSoup

from jobhunter.core.models import Job
from jobhunter.sources.base import JobSource, SourceFactory


@SourceFactory.register("atlassian")
class AtlassianSource(JobSource):
    def _fetch(self) -> List[Job]:
        data = self.http.get_json("https://www.atlassian.com/endpoint/careers/listings")
        items = data if isinstance(data, list) else data.get("listings", [])
        out = []
        for j in items:
            if not j.get("id"):
                continue
            locs = j.get("locations")
            out.append(Job(str(j["id"]), j.get("title", ""),
                           "; ".join(locs) if isinstance(locs, list) else str(locs or ""),
                           j.get("applyUrl") or f"https://www.atlassian.com/company/careers/details/{j['id']}"))
        return out


@SourceFactory.register("microsoft")
class MicrosoftSource(JobSource):
    """Legacy gcsservices search API; kept as a fallback behind the Eightfold source."""

    def _fetch(self) -> List[Job]:
        out = []
        for page in (1, 2, 3):
            url = ("https://gcsservices.careers.microsoft.com/search/api/v1/search?lc=India&l=en_us&flt=true"
                   f"&q=software%20engineer&o=Recent&pgSz=20&pg={page}")
            jobs = ((self.http.get_json(url).get("operationResult") or {}).get("result") or {}).get("jobs") or []
            for j in jobs:
                locs = (j.get("properties") or {}).get("locations") or []
                out.append(Job(str(j["jobId"]), j.get("title", ""),
                               "; ".join(locs) if isinstance(locs, list) else str(locs),
                               f"https://jobs.careers.microsoft.com/global/en/job/{j['jobId']}"))
            if len(jobs) < 20:
                break
        return out


@SourceFactory.register("google")
class GoogleSource(JobSource):
    URL = "https://www.google.com/about/careers/applications/jobs/results/"

    def _fetch(self) -> List[Job]:
        out, seen = [], set()
        for q in ("software engineer", "backend", "software developer"):
            page = self.http.get_text(self.URL, params={"location": "India", "q": q, "sort_by": "date"})
            for m in re.finditer(r"jobs/results/(\d+)-([a-z0-9\-]+)", page):
                jid, slug = m.groups()
                if jid not in seen:
                    seen.add(jid)
                    out.append(Job(jid, slug.replace("-", " ").title(), "India", f"{self.URL}{jid}-{slug}"))
        return out


@SourceFactory.register("deshaw")
class DEShawSource(JobSource):
    def _fetch(self) -> List[Job]:
        soup = BeautifulSoup(self.http.get_text("https://www.deshawindia.com/careers"), "html.parser")
        out, seen = [], set()
        for a in soup.select('a[href*="/careers/"]'):
            href = a.get("href", "")
            m = re.search(r"/careers/([a-z0-9\-]+-\d+)$", href.split("?")[0])
            if not m or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            raw = re.sub(r"^icon\s+", "", a.get_text(" ", strip=True))
            title = raw.split(" : ")[0].strip() or m.group(1).rsplit("-", 1)[0].replace("-", " ").title()
            out.append(Job(m.group(1), title, "India (Hyderabad/Bengaluru/Gurugram)",
                           href if href.startswith("http") else "https://www.deshawindia.com" + href))
        return out
