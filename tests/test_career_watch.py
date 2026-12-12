import career_watch as cw


def job(i, title="Software Engineer II", loc="Bengaluru, India"):
    return {"id": str(i), "title": title, "location": loc, "url": f"https://x/{i}"}


def test_title_matching():
    good = ["Software Engineer II", "Senior Software Engineer", "Backend Engineer", "SDE 2", "Member of Technical Staff",
            "Senior Member Tech", "Site Reliability Engineer", "Data Engineer", "Software Development Engineer"]
    bad = ["Engineering Manager", "Staff Software Engineer", "Principal Engineer", "Software Engineer Intern",
           "Sales Engineer", "QA Engineer", "Data Scientist", "Product Manager", "Lead Software Engineer",
           "Solutions Engineer", "Hardware Engineer"]
    assert all(cw.title_matches(t) for t in good), [t for t in good if not cw.title_matches(t)]
    assert not any(cw.title_matches(t) for t in bad), [t for t in bad if cw.title_matches(t)]


def test_location_matching(monkeypatch):
    monkeypatch.setattr(cw, "ALL_LOCATIONS", False)
    assert cw.location_matches("Hyderabad, Telangana")
    assert cw.location_matches("")
    assert not cw.location_matches("San Francisco, CA")
    monkeypatch.setattr(cw, "ALL_LOCATIONS", True)
    assert cw.location_matches("San Francisco, CA")


def test_stretch_flag():
    assert cw.is_stretch("Senior Software Engineer")
    assert not cw.is_stretch("Software Engineer II")


def _target(monkeypatch, jobs_by_call):
    calls = iter(jobs_by_call)
    monkeypatch.setattr(cw, "fetch", lambda kind, arg: next(calls))
    return {"name": "Acme", "sources": [("greenhouse", "acme")]}


def test_baseline_then_only_new_alerts(monkeypatch):
    sent = []
    t = _target(monkeypatch, [[job(1), job(2, "Sales Manager")], [job(1), job(2, "Sales Manager"), job(3), job(4, "Designer")]])
    state = {"companies": {}}
    cw.process_company(t, state, send=lambda m: sent.append(m) or True)
    assert len(sent) == 1 and "baseline" in sent[0]          # one digest, no per-job spam
    cw.process_company(t, state, send=lambda m: sent.append(m) or True)
    assert len(sent) == 2 and "NEW at Acme" in sent[1]        # only job 3 matches
    assert set(state["companies"]["Acme"]["seen"]) == {"1", "2", "3", "4"}


def test_failed_send_is_retried(monkeypatch):
    t = _target(monkeypatch, [[job(1)], [job(1), job(2)], [job(1), job(2)]])
    state = {"companies": {}}
    cw.process_company(t, state, send=lambda m: True)
    cw.process_company(t, state, send=lambda m: False)        # Telegram down
    assert "2" not in state["companies"]["Acme"]["seen"]
    sent = []
    cw.process_company(t, state, send=lambda m: sent.append(m) or True)
    assert len(sent) == 1


def test_many_new_roles_become_one_digest(monkeypatch):
    sent = []
    t = _target(monkeypatch, [[job(0)], [job(0)] + [job(i) for i in range(1, 10)]])
    state = {"companies": {}}
    cw.process_company(t, state, send=lambda m: True)
    cw.process_company(t, state, send=lambda m: sent.append(m) or True)
    assert len(sent) == 1 and "NEW roles" in sent[0]


def test_wrong_slug_falls_through_to_next_source(monkeypatch):
    def fake(kind, arg):
        if arg == "bad":
            raise RuntimeError("404")
        return [job(1)]
    monkeypatch.setattr(cw, "fetch", fake)
    src, jobs = cw.resolve({"name": "A", "sources": [("lever", "bad"), ("ashby", "good")]}, {})
    assert src == ("ashby", "good") and len(jobs) == 1


def test_unreachable_company_alerts_once(monkeypatch):
    monkeypatch.setattr(cw, "fetch", lambda k, a: (_ for _ in ()).throw(RuntimeError("down")))
    sent, state = [], {"companies": {}}
    t = {"name": "A", "sources": [("lever", "x")]}
    for _ in range(cw.FAIL_ALERT_AFTER + 3):
        cw.process_company(t, state, send=lambda m: sent.append(m) or True)
    assert len(sent) == 1


def test_parsers_with_sample_payloads(monkeypatch):
    class R:
        def __init__(self, data): self._d = data
        def json(self): return self._d
    monkeypatch.setattr(cw, "_get", lambda url, **kw: R({"jobs": [{"id": 5, "title": "SWE", "location": {"name": "Pune"}, "absolute_url": "u"}]}))
    assert cw.fetch_greenhouse("x")[0]["location"] == "Pune"
    monkeypatch.setattr(cw, "_get", lambda url, **kw: R([{"id": "abc", "text": "SWE", "categories": {"location": "Bengaluru"}, "hostedUrl": "u"}]))
    assert cw.fetch_lever("x")[0]["id"] == "abc"
    monkeypatch.setattr(cw, "_get", lambda url, **kw: R({"jobs": [{"id": "z", "title": "SWE", "location": "Bengaluru", "jobUrl": "u", "secondaryLocations": [{"location": "Pune"}]}]}))
    assert "Pune" in cw.fetch_ashby("x")[0]["location"]


def test_shaw_member_grade_and_location_variants(monkeypatch):
    monkeypatch.setattr(cw, "ALL_LOCATIONS", False)
    assert cw.title_matches("Senior Member, Tech or Lead Tech (GAI Tech)")
    assert not cw.title_matches("Lead, Tech (Trading Systems)")
    assert cw.location_matches("2 Locations")
    assert not cw.location_matches("San Jose, California")


def test_fetch_normalises_whitespace(monkeypatch):
    monkeypatch.setitem(cw.FETCHERS, "x", lambda a: [{"id": "1", "title": " SWE\n II ", "location": "Bangalore,\n  India", "url": "u"}])
    j = cw.fetch("x", "")[0]
    assert j["title"] == "SWE II" and j["location"] == "Bangalore, India"


def test_company_without_sources_is_not_monitored():
    state = {"companies": {}}
    out = cw.process_company({"name": "Uber", "sources": []}, state, send=lambda m: True)
    assert "NOT MONITORED" in out and "Uber" not in state["companies"]
