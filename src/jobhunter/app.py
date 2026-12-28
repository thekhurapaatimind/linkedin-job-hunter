"""Composition root: the only place that turns ``Settings`` into concrete objects and wires them together.

Everything else receives its collaborators through the constructor, so tests swap in fakes without patching.
"""
from __future__ import annotations

from typing import Iterable, List, Optional

from jobhunter.companies.catalog import targets_for
from jobhunter.companies.company import Company
from jobhunter.config.candidates import AAYUSHI, profile_for
from jobhunter.config.settings import Settings
from jobhunter.core.http import HttpClient
from jobhunter.evaluation.job_evaluator import JobEvaluator
from jobhunter.evaluation.match_scorer import MatchScorer
from jobhunter.evaluation.post_evaluator import PostEvaluator
from jobhunter.linkedin.job_board import LinkedInJobBoard
from jobhunter.linkedin.posts import DEFAULT_QUERIES, BrowserPostSource, WebSearchPostSource, post_sources
from jobhunter.llm.factory import evaluation_llm, scoring_llm
from jobhunter.notifications.base import Notifier, PrefixNotifier
from jobhunter.notifications.telegram import TelegramNotifier
from jobhunter.pipelines.career_watch import CareerWatchPipeline
from jobhunter.pipelines.job_hunt import JobHuntPipeline
from jobhunter.pipelines.post_hunt import PostHuntPipeline
from jobhunter.screening.role_matcher import RoleMatcher
from jobhunter.screening.rules import CompanyBlocklistRule, ScreeningChain
from jobhunter.sinks.base import Sink, SinkGroup
from jobhunter.sinks.google_sheets import SheetJobSink, SheetPostSink, SheetsGateway
from jobhunter.storage.sqlite_store import SqliteJobRepository, SqlitePostRepository
from jobhunter.storage.watch_state import JsonWatchStateStore
from jobhunter.tracker.career_tracker import CareerTracker
from jobhunter.tracker.triage import policy_for


class App:
    def __init__(self, settings: Settings):
        self.s = settings
        self.http = HttpClient()
        self.notifier: Notifier = TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)
        if settings.candidate != "abhinav":  # Abhinav's alerts keep their original, untagged form
            self.notifier = PrefixNotifier(self.notifier, f"[{profile_for(settings.candidate).first_name}]")
        self.sheets = SheetsGateway(settings.google_sheet_id, settings.google_creds_json)

    def job_hunt(self) -> JobHuntPipeline:
        s = self.s
        sinks: List[Sink] = [SheetJobSink(self.sheets)]
        if s.notion_api_key and s.notion_database_id:
            from jobhunter.sinks.notion import NotionJobSink

            sinks.insert(0, NotionJobSink(s.notion_api_key, s.notion_database_id))
        evaluator = JobEvaluator(evaluation_llm(s), ScreeningChain.default(s.blocked_companies, s.max_min_years),
                                 AAYUSHI)
        return JobHuntPipeline(LinkedInJobBoard(self.http), evaluator,
                               SqliteJobRepository(s.jobs_db_path, s.max_attempts), self.notifier, SinkGroup(sinks),
                               s.search_queries, s.search_location, s.pages_per_query, s.min_match_score)

    def post_hunt(self, min_score: int) -> PostHuntPipeline:
        s = self.s
        web = WebSearchPostSource(s.brave_api_key, s.serper_api_key)
        sources = post_sources(s.post_source, web, BrowserPostSource(s.linkedin_li_at_cookie))
        evaluator = PostEvaluator(evaluation_llm(s), AAYUSHI, CompanyBlocklistRule(s.blocked_companies))
        return PostHuntPipeline(sources, DEFAULT_QUERIES, evaluator, SqlitePostRepository(s.jobs_db_path),
                                self.notifier, SinkGroup([SheetPostSink(self.sheets)]), min_score)

    def tracker(self) -> CareerTracker:
        return CareerTracker(self.sheets, MatchScorer(scoring_llm(self.s), profile_for(self.s.candidate)),
                             self.s.score_max_per_run, policy_for(self.s.candidate))

    def career_watch(self, only: Optional[Iterable[str]] = None) -> CareerWatchPipeline:
        wanted = {n.lower() for n in only or ()}
        companies: List[Company] = [c for c in targets_for(self.s.candidate) if not wanted or c.name.lower() in wanted]
        return CareerWatchPipeline(companies, JsonWatchStateStore(self.s.watch_state_path), self.notifier,
                                   RoleMatcher(self.s.all_locations, self.s.alert_all_cities), self.http,
                                   tracker=self.tracker() if self.s.google_sheet_id else None,
                                   rate_limited_file=self.s.rate_limited_file)
