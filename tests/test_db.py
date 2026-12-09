import db


def test_retry_then_fail(tmp_path):
    p = str(tmp_path / "j.db")
    db.init_db(p)
    job = {"job_id": "1", "title": "t", "company": "c"}
    assert db.should_process("1", 3, p)
    assert db.record_failure(job, "x", p, max_attempts=3) == 1
    assert db.should_process("1", 3, p)
    db.record_failure(job, "x", p, 3)
    db.record_failure(job, "x", p, 3)
    assert db.get_job_state("1", p) == ("FAILED", 3)
    assert not db.should_process("1", 3, p)


def test_finished_job_not_reprocessed_but_pending_alert_is(tmp_path):
    p = str(tmp_path / "j.db")
    db.init_db(p)
    db.save_job({"job_id": "a", "title": "t", "company": "c", "location": "", "apply_url": "", "status": "SKIPPED"}, p)
    db.save_job({"job_id": "b", "title": "t", "company": "c", "location": "", "apply_url": "", "status": "PENDING_ALERT"}, p)
    assert not db.should_process("a", 3, p)
    assert db.should_process("b", 3, p)


def test_old_schema_migrates(tmp_path):
    import sqlite3
    p = str(tmp_path / "old.db")
    with sqlite3.connect(p) as c:
        c.execute("CREATE TABLE jobs (job_id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT, apply_url TEXT,"
                  " score INTEGER, verdict TEXT, summary TEXT, tailored_bullets TEXT, status TEXT DEFAULT 'NEW',"
                  " created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    db.init_db(p)
    db.save_job({"job_id": "z", "title": "t", "company": "c", "location": "", "apply_url": "", "status": "SKIPPED"}, p)
    assert db.get_job_state("z", p) == ("SKIPPED", 0)
