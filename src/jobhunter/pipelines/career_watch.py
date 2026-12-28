"""Career-page watcher: polls each target company's own job board and alerts the moment a matching role appears,
so the application can go in among the first few dozen.

First run per company is a baseline: one digest of what is already open, no per-job spam. After that only roles
not seen before are alerted. A matching role whose alert failed stays unseen, so the next run retries it.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Callable, Iterable, List, Optional

from jobhunter.companies.company import Company
from jobhunter.core.errors import SourceUnavailable
from jobhunter.core.http import HttpClient
from jobhunter.core.models import Job
from jobhunter.notifications import messages
from jobhunter.notifications.base import Notifier
from jobhunter.pipelines.base import Pipeline
from jobhunter.screening.role_matcher import RoleMatcher
from jobhunter.sources.base import JobSource, SourceFactory, SourceSpec
from jobhunter.storage.watch_state import CompanyWatchState, JsonWatchStateStore, WatchState
from jobhunter.tracker.career_tracker import CareerTracker

MAX_ALERTS_PER_COMPANY = 6   # more new roles than this in one run are sent as one digest
RATE_LIMIT_WAIT = 90         # seconds before rate-limited companies get one more try at the end of a pass
FAIL_ALERT_AFTER = 8         # consecutive failed runs before a "source is broken" alert
PRUNE_AFTER_DAYS = 45


class CareerWatchPipeline(Pipeline[Company]):
    title = "Career watch"

    def __init__(self, companies: Iterable[Company], store: JsonWatchStateStore, notifier: Notifier,
                 matcher: RoleMatcher, http: HttpClient, tracker: Optional[CareerTracker] = None,
                 clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
                 pause: Callable[[float], None] = time.sleep, rate_limited_file: str = ""):
        super().__init__()
        self.companies = list(companies)
        self.store, self.notifier, self.matcher, self.http, self.tracker = store, notifier, matcher, http, tracker
        self.clock = clock
        self._pause = pause
        self.state = WatchState()
        self.log: List[str] = []
        self.rate_limited: List[Company] = []
        self.rate_limited_file = rate_limited_file  # names still refused, so CI can retry from another address

    def build_source(self, spec: SourceSpec) -> JobSource:
        return SourceFactory.create(spec, self.http)

    # ------------------------------------------------------------------ template-method steps
    def setup(self) -> None:
        self.state = self.store.load()

    def items(self) -> Iterable[Company]:
        return self.companies

    def process(self, company: Company) -> None:
        line = self.watch(company)
        if ": FAILED" in line and "429" in line:
            self.rate_limited.append(company)
        else:
            self.log.append(line)
        self._pause(0.5)

    def _retry_rate_limited(self) -> None:
        """One more try for companies whose site answered 429, after the rest of the pass gave it time to cool."""
        if not self.rate_limited:
            return
        self._pause(RATE_LIMIT_WAIT)
        for company in self.rate_limited:
            entry = self.state.for_company(company.name)
            entry.fails = max(0, entry.fails - 1)  # both tries count as one failed pass
            self.log.append(self.watch(company))
        self.rate_limited = [c for c in self.rate_limited if self.state.for_company(c.name).fails]
        if self.rate_limited_file:
            with open(self.rate_limited_file, "w", encoding="utf-8") as fh:
                fh.write(",".join(c.name for c in self.rate_limited))

    def finish(self) -> int:
        self._retry_rate_limited()
        self.store.save(self.state)
        if self.tracker:
            try:
                self.log.extend(self.tracker.flush())
            except Exception as exc:  # noqa: BLE001 - the sheet must never block alerts or state
                self.log.append(f"tracker: FAILED ({exc})")
        print("\n".join(self.log))
        return 0

    # ------------------------------------------------------------------ one company
    def watch(self, company: Company) -> str:
        if not company.monitored:
            return f"{company.name}: NOT MONITORED ({company.note or 'no public career feed configured'})"
        entry = self.state.for_company(company.name)
        try:
            source, jobs = company.open_roles(self.build_source, preferred=entry.source)
        except SourceUnavailable as exc:
            entry.fails += 1
            if entry.fails == FAIL_ALERT_AFTER:
                self.notifier.send(messages.source_down(company.name, exc))
            return f"{company.name}: FAILED ({exc})"

        entry.fails = 0
        entry.source = SourceSpec(source.kind, source.arg)
        matching = [j for j in jobs if self.matcher.matches(j)]
        if self.tracker:
            self.tracker.stage(company.name, source, matching)
        if not entry.initialized:
            return self._baseline(company, entry, jobs, source.kind)
        return self._alert_new(company, entry, jobs, source.kind)

    def _wanted(self, job: Job) -> bool:
        return self.matcher.matches(job) and self.matcher.wants_alert(job)

    def _baseline(self, company: Company, entry: CompanyWatchState, jobs: List[Job], kind: str) -> str:
        wanted = [j for j in jobs if self._wanted(j)]
        if not wanted or self.notifier.send(messages.career_digest(company.name, wanted, "currently open (baseline)")):
            ts = self.clock().isoformat()
            entry.initialized = True
            entry.seen.update({j.id: ts for j in jobs})
        return f"{company.name}: baseline via {kind}, {len(jobs)} jobs, {len(wanted)} matching"

    def _alert_new(self, company: Company, entry: CompanyWatchState, jobs: List[Job], kind: str) -> str:
        new = [j for j in jobs if j.id not in entry.seen]
        wanted = [j for j in new if self._wanted(j)]
        if len(wanted) > MAX_ALERTS_PER_COMPANY:
            delivered = wanted if self.notifier.send(messages.career_digest(company.name, wanted, "NEW roles")) else []
        else:
            delivered = [j for j in wanted if self.notifier.send(messages.career_alert(
                company.name, j, self.matcher.is_stretch(j.title), self.matcher.is_priority_city(j.location)))]
        done = {j.id for j in delivered}
        ts = self.clock().isoformat()
        for j in new:
            if j.id in done or not self._wanted(j):
                entry.seen[j.id] = ts
        entry.prune((j.id for j in jobs), self.clock(), PRUNE_AFTER_DAYS)
        return f"{company.name}: {kind}, {len(jobs)} jobs, {len(new)} new, {len(delivered)} alerted"

    # ------------------------------------------------------------------ dry run
    def discover(self, verbose: bool = False) -> None:
        """Probe every source, print what it returns. No state, no alerts."""
        print(f"{'company':16} {'source':28} {'jobs':>5} {'match':>6}  sample matching titles")
        for company in self.companies:
            for spec in company.sources:
                try:
                    source = self.build_source(spec)
                    jobs, status = source.fetch_jobs(), "ok"
                except Exception as exc:  # noqa: BLE001
                    jobs, status = [], f"ERR {type(exc).__name__}: {str(exc)[:60]}"
                matching = [j for j in jobs if self.matcher.matches(j)]
                sample = " | ".join(f"{j.title} [{j.location[:25]}]" for j in matching[:3])
                print(f"{company.name:16} {str(spec):28} {len(jobs):>5} {len(matching):>6}  "
                      f"{sample if status == 'ok' else status}")
                if matching:  # one description, to show that this source can be scored
                    pick = next((j for j in matching if not self.matcher.is_stretch(j.title)), matching[0])
                    text = source.description(pick)
                    if not text and pick is not matching[-1]:  # one posting can be a placeholder; try another
                        pick = matching[-1]
                        text = source.description(pick)
                    print(f"    description: {len(text)} chars, {source.location(pick)[:60]} | {pick.title[:40]} | "
                          f"{text[:80]}")
                if verbose:
                    for j in jobs:
                        print(f"    - {j.title} [{j.location}] match={self.matcher.matches(j)}")
                if jobs:
                    break
            self._pause(0.5)
