import json
import sqlite3
from datetime import datetime, timezone

from jobhunter.core.models import JobPosting
from jobhunter.sources.base import SourceSpec
from jobhunter.storage import JobStatus, JsonWatchStateStore, SqliteJobRepository

JOB = JobPosting("1", "t", "c")


def repo(tmp_path, name="j.db"):
    r = SqliteJobRepository(str(tmp_path / name), max_attempts=3)
    r.init()
    return r


def test_retry_then_fail(tmp_path):
    r = repo(tmp_path)
    assert r.should_process("1")
    assert r.record_failure(JOB, "x") == 1 and r.should_process("1")
    r.record_failure(JOB, "x")
    r.record_failure(JOB, "x")
    assert r.state("1") == ("FAILED", 3) and not r.should_process("1")


def test_finished_job_not_reprocessed_but_pending_alert_is(tmp_path):
    r = repo(tmp_path)
    r.save(JobPosting("a", "t", "c"), JobStatus.SKIPPED)
    r.save(JobPosting("b", "t", "c"), JobStatus.PENDING_ALERT)
    assert not r.should_process("a") and r.should_process("b")


def test_old_schema_migrates(tmp_path):
    p = tmp_path / "old.db"
    with sqlite3.connect(p) as c:
        c.execute("CREATE TABLE jobs (job_id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT, apply_url TEXT,"
                  " score INTEGER, verdict TEXT, summary TEXT, tailored_bullets TEXT, status TEXT DEFAULT 'NEW',"
                  " created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    r = repo(tmp_path, "old.db")
    r.save(JobPosting("z", "t", "c"), JobStatus.SKIPPED)
    assert r.state("z") == ("SKIPPED", 0)


def test_watch_state_round_trip_keeps_old_format(tmp_path):
    p = tmp_path / "s.json"
    p.write_text(json.dumps({"companies": {"Stripe": {"seen": {"1": "2026-12-01T00:00:00+00:00"}, "fails": 0,
                                                      "source": ["greenhouse", "stripe"], "initialized": True}}}))
    store = JsonWatchStateStore(str(p))
    state = store.load()
    entry = state.for_company("Stripe")
    assert entry.source == SourceSpec("greenhouse", "stripe") and entry.initialized
    store.save(state)
    assert json.loads(p.read_text())["companies"]["Stripe"]["source"] == ["greenhouse", "stripe"]


def test_prune_forgets_only_old_vanished_roles():
    from jobhunter.storage import CompanyWatchState

    now = datetime(2026, 12, 13, tzinfo=timezone.utc)
    e = CompanyWatchState(seen={"old": "2026-09-01T00:00:00+00:00", "live": "2026-09-01T00:00:00+00:00",
                                "recent": "2026-12-10T00:00:00+00:00"})
    e.prune(["live"], now, keep_days=45)
    assert set(e.seen) == {"live", "recent"}


def test_committed_state_file_loads():
    state = JsonWatchStateStore("data/career_state.json").load()
    assert "Stripe" in state.companies
