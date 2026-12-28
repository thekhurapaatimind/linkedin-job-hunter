"""All runtime configuration, read from the environment exactly once.

Every other module receives a ``Settings`` object (or the values it needs) instead of calling ``os.getenv``
itself. That keeps configuration in one place and lets tests build a ``Settings`` by hand.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from typing import Mapping, Optional, Tuple

DEFAULT_SEARCH_QUERIES = (
    "Software Engineer II", "SDE 2", "Backend Engineer", "Java Backend Engineer",
    "Senior Software Engineer", "Platform Engineer",
)


def _split_lines(raw: str) -> Tuple[str, ...]:
    return tuple(q.strip() for q in raw.replace("||", "\n").splitlines() if q.strip())


def _split_csv(raw: str) -> Tuple[str, ...]:
    return tuple(x.strip() for x in raw.split(",") if x.strip())


def _flag(value: Optional[str]) -> bool:
    return (value or "").strip().lower() in ("1", "true", "yes")


@dataclass(frozen=True)
class Settings:
    # credentials
    groq_api_key: str = ""
    anthropic_api_key: str = ""
    claude_oauth_token: str = ""
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    notion_api_key: str = ""
    notion_database_id: str = ""
    google_sheet_id: str = ""
    google_creds_json: str = ""
    linkedin_li_at_cookie: str = ""
    brave_api_key: str = ""
    serper_api_key: str = ""

    # LinkedIn job hunt
    search_queries: Tuple[str, ...] = DEFAULT_SEARCH_QUERIES
    search_location: str = "Bengaluru, Karnataka, India"
    min_match_score: int = 75
    pages_per_query: int = 2
    max_attempts: int = 3
    blocked_companies: Tuple[str, ...] = ()
    max_min_years: int = 5

    # hiring-manager posts
    post_source: str = "auto"  # auto | web | browser | both

    # career-page watcher and tracker
    all_locations: bool = False
    alert_all_cities: bool = False
    score_model: str = "claude-sonnet-5-5"
    score_max_per_run: int = 60
    candidate: str = "abhinav"  # whose watcher this is: abhinav | aayushi (profile, companies, triage rules)

    # files
    jobs_db_path: str = "data/jobs.db"
    watch_state_path: str = "data/career_state.json"
    rate_limited_file: str = ""  # where a watch pass writes the names of companies that still answer 429
    tracker_seed_path: str = "data/tracker_seed.json"
    step_summary_path: str = ""

    @classmethod
    def from_env(cls, env: Optional[Mapping[str, str]] = None) -> "Settings":
        e = os.environ if env is None else env
        g = lambda k, d="": e.get(k) or d  # noqa: E731
        queries = g("SEARCH_QUERIES") or g("SEARCH_KEYWORDS")
        return cls(
            groq_api_key=g("GROQ_API_KEY") or g("OPENAI_API_KEY"),
            anthropic_api_key=g("ANTHROPIC_API_KEY"),
            claude_oauth_token=g("CLAUDE_CODE_OAUTH_TOKEN"),
            telegram_bot_token=g("TELEGRAM_BOT_TOKEN"),
            telegram_chat_id=g("TELEGRAM_CHAT_ID"),
            notion_api_key=g("NOTION_API_KEY"),
            notion_database_id=g("NOTION_DATABASE_ID"),
            google_sheet_id=g("GOOGLE_SHEET_ID"),
            google_creds_json=g("GOOGLE_CREDS_JSON"),
            linkedin_li_at_cookie=g("LINKEDIN_LI_AT_COOKIE"),
            brave_api_key=g("BRAVE_API_KEY"),
            serper_api_key=g("SERPER_API_KEY"),
            search_queries=_split_lines(queries) if queries else DEFAULT_SEARCH_QUERIES,
            search_location=g("SEARCH_LOCATION", cls.search_location),
            min_match_score=int(g("MIN_MATCH_SCORE", "75")),
            pages_per_query=int(g("PAGES_PER_QUERY", "2")),
            max_attempts=int(g("MAX_ATTEMPTS", "3")),
            blocked_companies=_split_csv(g("BLOCKED_COMPANIES")),
            max_min_years=int(g("MAX_MIN_YEARS", "5")),
            post_source=g("POST_SOURCE", "auto").lower(),
            all_locations=_flag(g("CAREER_ALL_LOCATIONS")),
            alert_all_cities=_flag(g("CAREER_ALERT_ALL_CITIES")),
            score_model=g("CAREER_SCORE_MODEL", cls.score_model),
            score_max_per_run=int(g("CAREER_SCORE_MAX", "60")),
            candidate=g("CANDIDATE", "abhinav").strip().lower(),
            jobs_db_path=g("JOBS_DB_PATH", cls.jobs_db_path),
            watch_state_path=g("CAREER_STATE_FILE", cls.watch_state_path),
            rate_limited_file=g("CAREER_RATE_LIMITED_FILE", ""),
            tracker_seed_path=g("TRACKER_SEED_FILE", cls.tracker_seed_path),
            step_summary_path=g("GITHUB_STEP_SUMMARY"),
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Process-wide settings (read once). ``.env`` is loaded when python-dotenv is installed."""
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:  # pragma: no cover - dotenv is optional at runtime
        pass
    return Settings.from_env()
