"""Sources for hosted applicant-tracking systems. One class per ATS; the argument is the board slug."""
from __future__ import annotations

import re
import time
from typing import Dict, List

import requests
from bs4 import BeautifulSoup

from jobhunter.core.models import Job
from jobhunter.core.text import html_to_text, page_description
from jobhunter.sources.base import JobSource, SourceFactory


@SourceFactory.register("greenhouse")
class GreenhouseSource(JobSource):
    open_descriptions = True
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
    open_descriptions = True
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
    open_descriptions = True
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

    Workday rate-limits shared CI addresses (HTTP 429), so the source asks for as little as possible: the first
    page reveals the tenant's own id for the India filter, and only the filtered list is paged. Waits between
    retries are handled here (``Retry-After`` when present). When a later page is refused, the pages already
    read are kept instead of failing the whole company.
    """
    PAGE = 20
    MAX_PAGES = 15  # NVIDIA lists about 220 engineering jobs in India
    PAGE_PAUSE = 3
    RETRY_WAITS = (10, 30)
    RETRY_STATUS = (429, 500, 502, 503, 504)
    COUNTRY = "India"

    def __init__(self, arg, http, pause=time.sleep):
        super().__init__(arg, http)
        self._pause = pause
        self._locations: Dict[str, str] = {}

    def _description(self, job: Job) -> str:
        tenant, host, site = self.arg.split("|")
        self._pause(self.PAGE_PAUSE)
        info = self.http.get_json(f"https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{job.id}",
                                  headers={"Accept": "application/json"}).get("jobPostingInfo") or {}
        # the list only says "2 Locations"; the posting names them
        self._locations[job.id] = "; ".join(p for p in [info.get("location"), *(info.get("additionalLocations") or [])]
                                            if p)
        return html_to_text(info.get("jobDescription", ""))

    def location(self, job: Job) -> str:
        return self._locations.get(job.id) or job.location

    def _post(self, url: str, payload: dict) -> dict:
        base = url.split("/wday/")[0]
        headers = {"Accept": "application/json", "Content-Type": "application/json", "Origin": base,
                   "Referer": base + "/", "Accept-Language": "en-US"}
        for attempt in range(len(self.RETRY_WAITS) + 1):
            try:
                return self.http.post_json(url, payload, headers=headers)
            except requests.HTTPError as exc:
                resp = exc.response
                if resp is None or resp.status_code not in self.RETRY_STATUS or attempt == len(self.RETRY_WAITS):
                    raise
                header = (resp.headers or {}).get("Retry-After", "")
                wait = float(header) if header.replace(".", "", 1).isdigit() else self.RETRY_WAITS[attempt]
                self._pause(min(wait, 90))
        raise AssertionError("unreachable")

    @classmethod
    def _country_facet(cls, facets, parameter: str = "") -> Dict[str, List[str]]:
        """The tenant's facet for COUNTRY, e.g. ``{"locationCountry": ["<id>"]}``. Groups can be nested."""
        for item in facets or []:
            param = item.get("facetParameter") or parameter
            if item.get("id") and param and item.get("descriptor", "").strip().lower() == cls.COUNTRY.lower():
                return {param: [item["id"]]}
            found = cls._country_facet(item.get("values"), param)
            if found:
                return found
        return {}

    def _fetch(self) -> List[Job]:
        tenant, host, site = self.arg.split("|")
        base = f"https://{tenant}.{host}.myworkdayjobs.com"
        url = f"{base}/wday/cxs/{tenant}/{site}/jobs"

        def read(facets: dict, page: int) -> dict:
            return self._post(url, {"appliedFacets": facets, "limit": self.PAGE, "offset": page * self.PAGE,
                                    "searchText": "engineer"})

        def to_jobs(data: dict) -> List[Job]:
            return [Job(p.get("externalPath", ""), p.get("title", ""), p.get("locationsText", ""),
                        f"{base}/{site}{p.get('externalPath', '')}") for p in data.get("jobPostings", [])]

        first = read({}, 0)
        facets = self._country_facet(first.get("facets"))
        out: List[Job] = [] if facets else to_jobs(first)
        if not facets and len(out) < self.PAGE:
            return out
        for page in range(0 if facets else 1, self.MAX_PAGES):
            self._pause(self.PAGE_PAUSE)
            try:
                jobs = to_jobs(read(facets, page))
            except requests.HTTPError as exc:
                if not out:
                    raise
                print(f"workday {tenant}: kept {len(out)} jobs, page {page + 1} refused ({exc})"[:160])
                break
            out += jobs
            if len(jobs) < self.PAGE:
                break
        return out


@SourceFactory.register("talentbrew")
class TalentBrewSource(JobSource):
    """arg = ``host|organisation id|keyword`` for TalentBrew career sites (used by Palo Alto Networks)."""
    PAGE = 100
    MAX_PAGES = 5

    def _description(self, job: Job) -> str:
        page = self.http.get_text(job.url)
        block = BeautifulSoup(page, "html.parser").select_one(".ats-description, .job-description")
        text = html_to_text(str(block)) if block else page_description(page)
        if len(text) < 300:
            raise ValueError(f"no description in a {len(page)}-character page")
        return text

    def _fetch(self) -> List[Job]:
        host, org, keyword = self.arg.split("|")
        out: List[Job] = []
        for page in range(1, self.MAX_PAGES + 1):
            data = self.http.get_json(
                f"https://{host}/en/search-jobs/results",
                params={"ActiveFacetID": 0, "CurrentPage": page, "RecordsPerPage": self.PAGE, "Distance": 50,
                        "RadiusUnitType": 0, "Keywords": keyword, "Location": "", "ShowRadius": "False",
                        "IsPagination": "False", "FacetType": 0, "SearchResultsModuleName": "Search Results",
                        "SearchFiltersModuleName": "Search Filters", "SortCriteria": 1, "SortDirection": 1,
                        "SearchType": 5, "OrganizationIds": org},
                headers={"X-Requested-With": "XMLHttpRequest", "Referer": f"https://{host}/en/search-jobs"})
            links = BeautifulSoup(data.get("results") or "", "html.parser").select("a[data-job-id]")
            for a in links:
                title, loc = a.find(["h2", "h3"]), a.select_one("[class*=location]")
                out.append(Job(a["data-job-id"], (title or a).get_text(" ", strip=True),
                               loc.get_text(" ", strip=True) if loc else "", f"https://{host}{a['href']}"))
            if len(links) < self.PAGE:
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
    API = "https://api.rippling.com/platform/api/ats/v1/board/{slug}/jobs"

    def _description(self, job: Job) -> str:
        data = self.http.get_json(f"{self.API.format(slug=self.arg)}/{job.id}").get("description") or ""
        parts = [data.get("role"), data.get("company")] if isinstance(data, dict) else [data]
        return html_to_text(" ".join(p for p in parts if p))

    def _fetch(self) -> List[Job]:
        data = self.http.get_json(self.API.format(slug=self.arg))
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

    PAGE = 10
    MAX_JOBS = 200

    def __init__(self, arg, http, pause=time.sleep):
        super().__init__(arg, http)
        self._pause = pause

    def _description(self, job: Job) -> str:
        host, domain, _ = self.arg.split("|")
        self._pause(2)
        data = self.http.get_json(f"https://{host}/api/pcsx/position_details",
                                  params={"position_id": job.id, "domain": domain, "hl": "en"},
                                  headers={"Referer": job.url, "Accept": "application/json"})
        return html_to_text((data.get("data") or {}).get("jobDescription", ""))

    def _fetch(self) -> List[Job]:
        host, domain, location = self.arg.split("|")
        out: List[Job] = []
        for start in range(0, self.MAX_JOBS, self.PAGE):  # newest first, whole list
            if start:
                self._pause(2)
            try:
                data = self.http.get_json(
                    f"https://{host}/api/pcsx/search",
                    params={"domain": domain, "query": "software engineer", "location": location, "start": start,
                            "sort_by": "timestamp"},
                    headers={"Referer": f"https://{host}/careers", "Accept": "application/json"})
            except requests.RequestException as exc:
                if not out:
                    raise
                print(f"eightfold {domain}: kept {len(out)} jobs, next page refused ({exc})"[:160])
                break
            positions = (data.get("data") or {}).get("positions") or []
            for j in positions:
                locs = j.get("locations") or []
                out.append(Job(str(j["id"]), j.get("name", ""),
                               "; ".join(locs) if isinstance(locs, list) else str(locs),
                               f"https://{host}{j.get('positionUrl') or '/careers/job/' + str(j['id'])}"))
            if len(positions) < self.PAGE:
                break
        return out
