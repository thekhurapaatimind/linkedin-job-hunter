"""Sources for hosted applicant-tracking systems. One class per ATS; the argument is the board slug."""
from __future__ import annotations

import re
import time
from typing import Dict, List

import requests
from bs4 import BeautifulSoup

from jobhunter.core.models import Job
from jobhunter.core.text import html_to_text
from jobhunter.sources.base import JobSource, SourceFactory


@SourceFactory.register("greenhouse")
class GreenhouseSource(JobSource):
    API = "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs"

    def _fetch(self) -> List[Job]:
        try:
            data = self.http.get_json(self.API.format(slug=self.arg))
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                return self._from_html()  # some boards only render on job-boards.greenhouse.io
            raise
        return [Job(str(j["id"]), j.get("title", ""), (j.get("location") or {}).get("name", ""),
                    j.get("absolute_url", "")) for j in data.get("jobs", [])]

    def _from_html(self) -> List[Job]:
        out: List[Job] = []
        seen = set()
        for page in range(1, 16):
            html = self.http.get_text(f"https://job-boards.greenhouse.io/{self.arg}", params={"page": page})
            added = 0
            for a in BeautifulSoup(html, "html.parser").select('a[href*="/jobs/"]'):
                m = re.search(r"/jobs/(\d+)", a.get("href", ""))
                if not m or m.group(1) in seen:
                    continue
                seen.add(m.group(1))
                ps = [p.get_text(" ", strip=True) for p in a.find_all("p")]
                out.append(Job(m.group(1), ps[0] if ps else a.get_text(" ", strip=True),
                               ps[1] if len(ps) > 1 else "", a["href"]))
                added += 1
            if not added:
                break
        return out

    def description(self, job: Job) -> str:
        try:
            return html_to_text(self.http.get_json(f"{self.API.format(slug=self.arg)}/{job.id}").get("content", ""))
        except Exception:  # noqa: BLE001 - a missing description only means no score
            return ""


@SourceFactory.register("lever")
class LeverSource(JobSource):
    def _fetch(self) -> List[Job]:
        data = self.http.get_json(f"https://api.lever.co/v0/postings/{self.arg}?mode=json")
        return [Job(j["id"], j.get("text", ""), (j.get("categories") or {}).get("location") or "",
                    j.get("hostedUrl", "")) for j in data]

    def description(self, job: Job) -> str:
        try:
            d = self.http.get_json(f"https://api.lever.co/v0/postings/{self.arg}/{job.id}")
            return html_to_text(d.get("descriptionPlain") or d.get("description", ""))
        except Exception:  # noqa: BLE001
            return ""


@SourceFactory.register("ashby")
class AshbySource(JobSource):
    def __init__(self, arg, http):
        super().__init__(arg, http)
        self._descriptions: Dict[str, str] = {}

    def _fetch(self) -> List[Job]:
        data = self.http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{self.arg}")
        out = []
        for j in data.get("jobs", []):
            self._descriptions[str(j["id"])] = j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", ""))
            if j.get("isListed") is False:
                continue
            locs = [j.get("location") or ""] + [s.get("location", "") if isinstance(s, dict) else str(s)
                                                for s in j.get("secondaryLocations") or []]
            out.append(Job(str(j["id"]), j.get("title", ""), "; ".join(l for l in locs if l), j.get("jobUrl", "")))
        return out

    def description(self, job: Job) -> str:
        if not self._descriptions:
            try:
                self._fetch()
            except Exception:  # noqa: BLE001
                return ""
        return self._descriptions.get(job.id, "")


@SourceFactory.register("workday")
class WorkdaySource(JobSource):
    """arg = ``tenant|wdN|site`` for <tenant>.<wdN>.myworkdayjobs.com/<site>.

    Workday rate-limits shared CI addresses (HTTP 429), so pages are fetched slowly and a 429 is retried with a
    growing wait (the ``Retry-After`` header when present) instead of failing the whole company.
    """
    PAGE = 20
    MAX_PAGES = 10
    PAGE_PAUSE = 1.5
    RETRY_WAITS = (6, 15, 30)

    def __init__(self, arg, http, pause=time.sleep):
        super().__init__(arg, http)
        self._pause = pause

    def _post(self, url: str, payload: dict) -> dict:
        base = url.split("/wday/")[0]
        headers = {"Accept": "application/json", "Content-Type": "application/json", "Origin": base,
                   "Referer": base + "/", "Accept-Language": "en-US"}
        for attempt in range(len(self.RETRY_WAITS) + 1):
            try:
                return self.http.post_json(url, payload, headers=headers)
            except requests.HTTPError as exc:
                resp = exc.response
                if resp is None or resp.status_code != 429 or attempt == len(self.RETRY_WAITS):
                    raise
                header = (resp.headers or {}).get("Retry-After", "")
                wait = float(header) if header.replace(".", "", 1).isdigit() else self.RETRY_WAITS[attempt]
                self._pause(min(wait, 90))
        raise AssertionError("unreachable")

    def _fetch(self) -> List[Job]:
        tenant, host, site = self.arg.split("|")
        base = f"https://{tenant}.{host}.myworkdayjobs.com"
        out: List[Job] = []
        for page in range(self.MAX_PAGES):
            if page:
                self._pause(self.PAGE_PAUSE)
            data = self._post(f"{base}/wday/cxs/{tenant}/{site}/jobs",
                              {"appliedFacets": {}, "limit": self.PAGE, "offset": page * self.PAGE,
                               "searchText": "engineer"})
            posts = data.get("jobPostings", [])
            out += [Job(p.get("externalPath", ""), p.get("title", ""), p.get("locationsText", ""),
                        f"{base}/{site}{p.get('externalPath', '')}") for p in posts]
            if len(posts) < self.PAGE:
                break
        return out


@SourceFactory.register("jobvite")
class JobviteSource(JobSource):
    def _fetch(self) -> List[Job]:
        soup = BeautifulSoup(self.http.get_text(f"https://jobs.jobvite.com/{self.arg}/jobs"), "html.parser")
        out, seen = [], set()
        for a in soup.select(f'a[href*="/{self.arg}/job/"]'):
            href = a["href"].split("?")[0]
            if href in seen:
                continue
            seen.add(href)
            row = a.find_parent("tr")
            loc = row.select_one(".jv-job-list-location") if row else None
            out.append(Job(href.rsplit("/", 1)[-1], a.get_text(" ", strip=True),
                           loc.get_text(" ", strip=True) if loc else "",
                           href if href.startswith("http") else "https://jobs.jobvite.com" + href))
        return out


@SourceFactory.register("rippling")
class RipplingSource(JobSource):
    def _fetch(self) -> List[Job]:
        data = self.http.get_json(f"https://api.rippling.com/platform/api/ats/v1/board/{self.arg}/jobs")
        items = data if isinstance(data, list) else data.get("jobs") or data.get("results") or []
        out = []
        for j in items:
            loc = j.get("workLocation") or j.get("location") or ""
            if isinstance(loc, dict):
                loc = loc.get("label") or loc.get("name") or ""
            jid = str(j.get("uuid") or j.get("id") or j.get("url"))
            out.append(Job(jid, j.get("name") or j.get("title") or "", str(loc),
                           j.get("url") or f"https://ats.rippling.com/{self.arg}/jobs/{jid}"))
        return out


@SourceFactory.register("eightfold")
class EightfoldSource(JobSource):
    """arg = ``host|domain|location`` for Eightfold PCS career sites (used by Microsoft)."""

    def _fetch(self) -> List[Job]:
        host, domain, location = self.arg.split("|")
        out = []
        for start in range(0, 40, 10):  # newest first; 4 gentle pages catch new postings
            if start:
                time.sleep(2)
            data = self.http.get_json(
                f"https://{host}/api/pcsx/search",
                params={"domain": domain, "query": "software engineer", "location": location, "start": start,
                        "sort_by": "timestamp"},
                headers={"Referer": f"https://{host}/careers", "Accept": "application/json"})
            positions = (data.get("data") or {}).get("positions") or []
            for j in positions:
                locs = j.get("locations") or []
                out.append(Job(str(j["id"]), j.get("name", ""),
                               "; ".join(locs) if isinstance(locs, list) else str(locs),
                               f"https://{host}{j.get('positionUrl') or '/careers/job/' + str(j['id'])}"))
            if len(positions) < 10:
                break
        return out
