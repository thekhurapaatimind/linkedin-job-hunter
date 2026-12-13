"""SQLite persistence for the LinkedIn job hunt and the hiring-post hunt (``data/jobs.db``, committed by CI).

The repositories hide SQL from the pipelines; a pipeline only asks "should I process this?" and "save this".
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Tuple

from jobhunter.core.models import Evaluation, HiringPost, JobPosting, PostEvaluation


class JobStatus(str, Enum):
    ALERTED = "ALERTED"
    PENDING_ALERT = "PENDING_ALERT"  # scored high but Telegram failed: retry next run
    SKIPPED = "SKIPPED"
    RETRY = "RETRY"                  # description or LLM failed: retry a few times
    FAILED = "FAILED"


RETRYABLE = (JobStatus.RETRY.value, JobStatus.PENDING_ALERT.value)


def _add_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    try:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
    except sqlite3.OperationalError:
        pass  # column already exists


@dataclass
class SqliteJobRepository:
    path: str
    max_attempts: int = 3

    def init(self) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT, apply_url TEXT,
                    score INTEGER, verdict TEXT, summary TEXT, rejection_reason TEXT, tailored_bullets TEXT,
                    status TEXT DEFAULT 'NEW', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")
            # migrations for databases created by older versions
            _add_column(conn, "jobs", "rejection_reason", "TEXT")
            _add_column(conn, "jobs", "attempts", "INTEGER DEFAULT 0")
            _add_column(conn, "jobs", "posted_at", "TEXT")

    def state(self, job_id: str) -> Optional[Tuple[str, int]]:
        """(status, attempts) or None if the job was never seen."""
        with sqlite3.connect(self.path) as conn:
            row = conn.execute("SELECT status, COALESCE(attempts, 0) FROM jobs WHERE job_id = ?", (job_id,)).fetchone()
        return (row[0], row[1]) if row else None

    def should_process(self, job_id: str) -> bool:
        """True for new jobs and for unfinished ones with retries left."""
        st = self.state(job_id)
        return st is None or (st[0] in RETRYABLE and st[1] < self.max_attempts)

    def save(self, job: JobPosting, status: JobStatus, ev: Optional[Evaluation] = None,
             reason: str = "", attempts: int = 0) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO jobs (job_id, title, company, location, apply_url, score, verdict, summary,
                    rejection_reason, tailored_bullets, status, attempts, posted_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", (
                job.job_id, job.title, job.company, job.location, job.apply_url,
                ev.score if ev else 0, ev.verdict.value if ev else "",
                "; ".join(ev.highlights) if ev else "", reason or (ev.rejection_reason if ev else ""),
                "\n".join(ev.pitch_bullets) if ev else "", status.value, attempts, job.posted_at))

    def record_failure(self, job: JobPosting, reason: str) -> int:
        """Remember a failed job so it is retried a few times, not forever. Returns the attempt count."""
        st = self.state(job.job_id)
        attempts = (st[1] if st else 0) + 1
        status = JobStatus.RETRY if attempts < self.max_attempts else JobStatus.FAILED
        self.save(job, status, reason=reason, attempts=attempts)
        return attempts


class PostStatus(str, Enum):
    ALERTED = "ALERTED"
    RETRY_ALERT = "RETRY_ALERT"
    SKIPPED = "SKIPPED"


@dataclass
class SqlitePostRepository:
    path: str

    def init(self) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS manager_posts (
                    post_id TEXT PRIMARY KEY, author TEXT, post_url TEXT, detected_role TEXT, score INTEGER,
                    verdict TEXT, extracted_contact TEXT, comment_draft TEXT, dm_draft TEXT,
                    status TEXT DEFAULT 'NEW', created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)""")

    def is_done(self, post_id: str) -> bool:
        with sqlite3.connect(self.path) as conn:
            return conn.execute("SELECT 1 FROM manager_posts WHERE post_id = ? AND status != ?",
                                (post_id, PostStatus.RETRY_ALERT.value)).fetchone() is not None

    def save(self, post: HiringPost, ev: PostEvaluation, status: PostStatus) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO manager_posts (post_id, author, post_url, detected_role, score, verdict,
                    extracted_contact, comment_draft, dm_draft, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (post.post_id, post.author, post.post_url, ev.detected_role, ev.score, ev.verdict.value,
                 post.extracted_contact, ev.comment_draft, ev.dm_draft, status.value))
