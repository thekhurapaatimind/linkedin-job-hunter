import sqlite3
from typing import Optional, Tuple

DB_PATH = "jobs.db"

# Statuses that mean "we saw this job but did not finish with it", so the next run should try again.
RETRYABLE_STATUSES = ("RETRY", "PENDING_ALERT")

_JOB_DEFAULTS = {
    "rejection_reason": "",
    "tailored_bullets": "",
    "summary": "",
    "verdict": "",
    "score": 0,
    "attempts": 0,
    "posted_at": "",
}


def _add_column(conn, table: str, column: str, ddl: str):
    try:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
    except sqlite3.OperationalError:
        pass  # column already exists


def init_db(db_path: str = DB_PATH):
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                title TEXT,
                company TEXT,
                location TEXT,
                apply_url TEXT,
                score INTEGER,
                verdict TEXT,
                summary TEXT,
                rejection_reason TEXT,
                tailored_bullets TEXT,
                status TEXT DEFAULT 'NEW',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        # Safe migrations for databases created by older versions
        _add_column(conn, "jobs", "rejection_reason", "TEXT")
        _add_column(conn, "jobs", "attempts", "INTEGER DEFAULT 0")
        _add_column(conn, "jobs", "posted_at", "TEXT")


def get_job_state(job_id: str, db_path: str = DB_PATH) -> Optional[Tuple[str, int]]:
    """(status, attempts) for a known job, or None if it has never been seen."""
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT status, COALESCE(attempts, 0) FROM jobs WHERE job_id = ?", (job_id,)
        ).fetchone()
    return (row[0], row[1]) if row else None


def job_exists(job_id: str, db_path: str = DB_PATH) -> bool:
    return get_job_state(job_id, db_path) is not None


def should_process(job_id: str, max_attempts: int, db_path: str = DB_PATH) -> bool:
    """True for new jobs and for unfinished ones that still have retries left."""
    state = get_job_state(job_id, db_path)
    if state is None:
        return True
    status, attempts = state
    return status in RETRYABLE_STATUSES and attempts < max_attempts


def save_job(job_data: dict, db_path: str = DB_PATH):
    record = {**_JOB_DEFAULTS, **job_data}
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            INSERT OR REPLACE INTO jobs
            (job_id, title, company, location, apply_url, score, verdict, summary, rejection_reason,
             tailored_bullets, status, attempts, posted_at)
            VALUES (:job_id, :title, :company, :location, :apply_url, :score, :verdict, :summary,
                    :rejection_reason, :tailored_bullets, :status, :attempts, :posted_at)
        """, record)


def record_failure(job: dict, reason: str, db_path: str = DB_PATH, max_attempts: int = 3):
    """Remember a job whose description or LLM call failed, so it is retried a few times, not forever."""
    state = get_job_state(job["job_id"], db_path)
    attempts = (state[1] if state else 0) + 1
    save_job({
        "job_id": job["job_id"],
        "title": job.get("title", ""),
        "company": job.get("company", ""),
        "location": job.get("location", ""),
        "apply_url": job.get("apply_url", ""),
        "posted_at": job.get("posted_at", ""),
        "status": "RETRY" if attempts < max_attempts else "FAILED",
        "rejection_reason": reason,
        "attempts": attempts,
    }, db_path)
    return attempts


# --- Hiring-manager posts ------------------------------------------------------------------

def init_post_db(db_path: str = DB_PATH):
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS manager_posts (
                post_id TEXT PRIMARY KEY,
                author TEXT,
                post_url TEXT,
                detected_role TEXT,
                score INTEGER,
                verdict TEXT,
                extracted_contact TEXT,
                comment_draft TEXT,
                dm_draft TEXT,
                status TEXT DEFAULT 'NEW',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)


def post_exists(post_id: str, db_path: str = DB_PATH) -> bool:
    with sqlite3.connect(db_path) as conn:
        return conn.execute(
            "SELECT 1 FROM manager_posts WHERE post_id = ? AND status != 'RETRY_ALERT'", (post_id,)
        ).fetchone() is not None


def save_manager_post(post_data: dict, db_path: str = DB_PATH):
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            INSERT OR REPLACE INTO manager_posts
            (post_id, author, post_url, detected_role, score, verdict, extracted_contact, comment_draft, dm_draft, status)
            VALUES (:post_id, :author, :post_url, :detected_role, :score, :verdict, :extracted_contact, :comment_draft, :dm_draft, :status)
        """, post_data)
