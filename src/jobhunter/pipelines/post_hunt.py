"""Hiring-manager post hunt: find posts -> evaluate -> alert with drafted comment and DM -> record."""
from __future__ import annotations

from typing import Iterable, Sequence

from jobhunter.core.errors import LLMError, RateLimited
from jobhunter.core.models import HiringPost, PostEvaluation
from jobhunter.evaluation.post_evaluator import PostEvaluator, looks_like_hiring_post
from jobhunter.linkedin.posts import PostSource, WebSearchPostSource
from jobhunter.notifications import messages
from jobhunter.notifications.base import Notifier
from jobhunter.pipelines.base import Pipeline, StopRun
from jobhunter.sinks.base import Sink
from jobhunter.storage.sqlite_store import PostStatus, SqlitePostRepository


class PostHuntPipeline(Pipeline[HiringPost]):
    title = "Hiring-manager post hunt"

    def __init__(self, sources: Sequence[PostSource], queries: Sequence[str], evaluator: PostEvaluator,
                 repo: SqlitePostRepository, notifier: Notifier, sinks: Sink[HiringPost, PostEvaluation],
                 min_score: int):
        super().__init__()
        self.sources, self.queries = list(sources), list(queries)
        self.evaluator, self.repo, self.notifier, self.sinks = evaluator, repo, notifier, sinks
        self.min_score = min_score
        self._seen: set = set()

    def setup(self) -> None:
        self.repo.init()
        print(f"=== {self.title} (sources: {', '.join(s.name for s in self.sources) or 'none'}) ===")

    def items(self) -> Iterable[HiringPost]:
        for source in self.sources:
            yield from source.posts(self.queries)

    def process(self, post: HiringPost) -> None:
        if post.post_id in self._seen or self.repo.is_done(post.post_id):
            return
        self._seen.add(post.post_id)
        if not looks_like_hiring_post(post.post_text):
            self.repo.save(post, PostEvaluation(score=0), PostStatus.SKIPPED)
            return
        self.stats["evaluated"] += 1
        try:
            ev = self.evaluator.evaluate(post)
        except RateLimited as exc:
            raise StopRun(f"LLM rate limit ({exc}); unsaved posts are retried next run") from exc
        except LLMError as exc:
            print(f"[Posts] LLM failure for {post.post_id}, continuing: {exc}")
            return
        except Exception as exc:  # noqa: BLE001 - one bad post must not kill the run
            print(f"[Posts] unexpected error for {post.post_id}: {exc}")
            return
        if ev.score < self.min_score:
            self.repo.save(post, ev, PostStatus.SKIPPED)
            return
        delivered = self.notifier.send(messages.post_alert(post, ev))
        self.sinks.publish(post, ev)
        self.repo.save(post, ev, PostStatus.ALERTED if delivered else PostStatus.RETRY_ALERT)
        self.stats["alerted"] += int(delivered)

    def finish(self) -> int:
        super().finish()
        web = next((s for s in self.sources if isinstance(s, WebSearchPostSource)), None)
        if web and web.all_failed:
            print(f"[Posts] ERROR: all {web.queries} web searches failed (check SERPER_API_KEY / BRAVE_API_KEY).")
            return 1
        return 0
