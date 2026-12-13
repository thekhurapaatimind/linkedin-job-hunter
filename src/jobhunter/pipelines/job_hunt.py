"""LinkedIn job hunt: search -> screen -> fetch description -> evaluate -> alert and record."""
from __future__ import annotations

import time
from typing import Callable, Iterable, Sequence

from jobhunter.core.errors import LLMError, RateLimited
from jobhunter.core.models import Evaluation, JobPosting
from jobhunter.evaluation.job_evaluator import JobEvaluator
from jobhunter.linkedin.job_board import LinkedInJobBoard
from jobhunter.notifications import messages
from jobhunter.notifications.base import Notifier
from jobhunter.pipelines.base import Pipeline, StopRun
from jobhunter.sinks.base import Sink
from jobhunter.storage.sqlite_store import JobStatus, SqliteJobRepository


class JobHuntPipeline(Pipeline[JobPosting]):
    title = "LinkedIn job hunt"

    def __init__(self, board: LinkedInJobBoard, evaluator: JobEvaluator, repo: SqliteJobRepository,
                 notifier: Notifier, sinks: Sink[JobPosting, Evaluation], queries: Sequence[str], location: str,
                 pages: int, min_score: int, detail_delay: float = 1.5, sleep: Callable[[float], None] = time.sleep):
        super().__init__()
        self.board, self.evaluator, self.repo = board, evaluator, repo
        self.notifier, self.sinks = notifier, sinks
        self.queries, self.location, self.pages = list(queries), location, pages
        self.min_score = min_score
        self.detail_delay = detail_delay
        self._sleep = sleep

    def setup(self) -> None:
        self.repo.init()

    def items(self) -> Iterable[JobPosting]:
        listings = self.board.search(self.queries, self.location, self.pages)
        self.stats["found"] = len(listings)
        print(f"Unique listings across {len(self.queries)} queries: {len(listings)}")
        return listings

    def process(self, job: JobPosting) -> None:
        if not self.repo.should_process(job.job_id):
            self.stats["known"] += 1
            return

        early = self.evaluator.prescreen(job)  # free: no description fetch, no LLM call
        if early:
            self.repo.save(job, JobStatus.SKIPPED, early)
            self.stats["prefiltered"] += 1
            return

        self._sleep(self.detail_delay)
        detail = self.board.detail(job.job_id)
        if not detail or not detail.description:
            self.repo.record_failure(job, "description unavailable")
            self.stats["failed"] += 1
            return
        if detail.closed:
            self.repo.save(job, JobStatus.SKIPPED, reason="closed")
            self.stats["closed"] += 1
            return

        try:
            ev = self.evaluator.evaluate(job, detail.description)
        except RateLimited as exc:
            raise StopRun(f"LLM rate limit ({exc}); unprocessed jobs are retried next run") from exc
        except LLMError as exc:
            self.repo.record_failure(job, f"llm: {exc}")
            self.stats["failed"] += 1
            return

        self.stats["evaluated"] += 1
        if ev.score < self.min_score:
            self.repo.save(job, JobStatus.SKIPPED, ev)
            return
        print(f"-> {job.title} @ {job.company}: {ev.score}/100, alerting")
        delivered = self.notifier.send(messages.job_alert(job, ev))
        self.sinks.publish(job, ev)  # best effort; never blocks the alert
        # PENDING_ALERT: scored, but Telegram failed, so the next run tries again
        self.repo.save(job, JobStatus.ALERTED if delivered else JobStatus.PENDING_ALERT, ev)
        self.stats["alerted"] += int(delivered)
