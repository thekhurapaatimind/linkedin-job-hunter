import db
import main
from llm import RateLimited, LLMError


def _jobs(n):
    return [{"job_id": str(i), "title": "Backend Engineer", "company": "Stripe", "location": "BLR",
             "apply_url": f"https://x/{i}", "posted_at": ""} for i in range(n)]


def test_flow(monkeypatch, tmp_path):
    p = str(tmp_path / "t.db")
    import db as dbm
    orig = {n: getattr(dbm, n) for n in ("init_db", "save_job", "should_process", "record_failure", "get_job_state")}
    monkeypatch.setattr(main, "init_db", lambda: orig["init_db"](p))
    monkeypatch.setattr(main, "save_job", lambda j: orig["save_job"](j, p))
    monkeypatch.setattr(main, "should_process", lambda i, m: orig["should_process"](i, m, p))
    monkeypatch.setattr(main, "record_failure", lambda j, r, max_attempts=3: orig["record_failure"](j, r, p, max_attempts))

    jobs = _jobs(5)
    jobs[1]["title"] = "Engineering Manager"
    monkeypatch.setattr(main, "SEARCH_QUERIES", ["q"])
    monkeypatch.setattr(main, "fetch_all_job_listings", lambda *a, **k: jobs)
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    details = {"0": {"description": "d", "closed": False}, "2": None, "3": {"description": "d", "closed": True},
               "4": {"description": "d", "closed": False}}
    monkeypatch.setattr(main, "fetch_job_detail", lambda i: details[i])
    sent = []
    monkeypatch.setattr(main, "send_job_alert", lambda j, r: sent.append(j["job_id"]) or True)
    monkeypatch.setattr(main, "add_job_to_notion", lambda j, r: None)
    monkeypatch.setattr(main, "sync_job_to_sheet", lambda j, r: None)

    def ev(profile, title, company, desc):
        if title == "Backend Engineer" and ev.n == 1:
            raise LLMError("bad json")
        ev.n += 1
        return {"score": 90, "verdict": "STRONG_MATCH", "matching_highlights": ["h"], "tailored_pitch_bullets": ["b"]}
    ev.n = 0
    monkeypatch.setattr(main, "evaluate_job", ev)
    main.run()

    assert len(sent) >= 1
    assert orig["get_job_state"]("1", p)[0] == "SKIPPED"        # prefiltered manager
    assert orig["get_job_state"]("2", p)[0] == "RETRY"          # description failed, retried later
    assert orig["get_job_state"]("3", p)[0] == "SKIPPED"        # closed


def test_ratelimit_stops_without_saving(monkeypatch, tmp_path):
    p = str(tmp_path / "t.db")
    import db as dbm
    monkeypatch.setattr(main, "init_db", lambda: dbm.init_db(p))
    saved = []
    monkeypatch.setattr(main, "save_job", lambda j: saved.append(j))
    monkeypatch.setattr(main, "should_process", lambda i, m: True)
    monkeypatch.setattr(main, "SEARCH_QUERIES", ["q"])
    monkeypatch.setattr(main, "fetch_all_job_listings", lambda *a, **k: _jobs(3))
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    monkeypatch.setattr(main, "fetch_job_detail", lambda i: {"description": "d", "closed": False})
    monkeypatch.setattr(main, "evaluate_job", lambda *a: (_ for _ in ()).throw(RateLimited("429")))
    main.run()
    assert saved == []


def test_failed_telegram_keeps_job_retryable(monkeypatch, tmp_path):
    monkeypatch.setattr(main, "init_db", lambda: None)
    saved = []
    monkeypatch.setattr(main, "save_job", lambda j: saved.append(j))
    monkeypatch.setattr(main, "should_process", lambda i, m: True)
    monkeypatch.setattr(main, "SEARCH_QUERIES", ["q"])
    monkeypatch.setattr(main, "fetch_all_job_listings", lambda *a, **k: _jobs(1))
    monkeypatch.setattr(main.time, "sleep", lambda s: None)
    monkeypatch.setattr(main, "fetch_job_detail", lambda i: {"description": "d", "closed": False})
    monkeypatch.setattr(main, "evaluate_job", lambda *a: {"score": "90", "verdict": "STRONG_MATCH"})
    monkeypatch.setattr(main, "send_job_alert", lambda j, r: False)
    monkeypatch.setattr(main, "add_job_to_notion", lambda j, r: None)
    monkeypatch.setattr(main, "sync_job_to_sheet", lambda j, r: (_ for _ in ()).throw(RuntimeError("sheet down")))
    main.run()
    assert saved[-1]["status"] == "PENDING_ALERT"
