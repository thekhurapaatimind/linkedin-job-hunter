import sqlite3

DB_PATH = "jobs.db"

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
        # Safe migration if table already exists without this column
        try:
            conn.execute("ALTER TABLE jobs ADD COLUMN rejection_reason TEXT")
        except sqlite3.OperationalError:
            pass  # Column already exists

def job_exists(job_id: str, db_path: str = DB_PATH) -> bool:
    with sqlite3.connect(db_path) as conn:
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM jobs WHERE job_id = ?", (job_id,))
        return cursor.fetchone() is not None

def save_job(job_data: dict, db_path: str = DB_PATH):
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            INSERT OR REPLACE INTO jobs
            (job_id, title, company, location, apply_url, score, verdict, summary, rejection_reason, tailored_bullets, status)
            VALUES (:job_id, :title, :company, :location, :apply_url, :score, :verdict, :summary, :rejection_reason, :tailored_bullets, :status)
        """, job_data)

# Append to db.py (do NOT remove existing code)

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
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM manager_posts WHERE post_id = ?", (post_id,))
        return cursor.fetchone() is not None

def save_manager_post(post_data: dict, db_path: str = DB_PATH):
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            INSERT OR REPLACE INTO manager_posts
            (post_id, author, post_url, detected_role, score, verdict, extracted_contact, comment_draft, dm_draft, status)
            VALUES (:post_id, :author, :post_url, :detected_role, :score, :verdict, :extracted_contact, :comment_draft, :dm_draft, :status)
        """, post_data)