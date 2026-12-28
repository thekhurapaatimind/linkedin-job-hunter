import pytest

from fakes import FakeHttp, StubSource, job
from jobhunter.companies.company import Company, company
from jobhunter.core.errors import SourceUnavailable
from jobhunter.core.models import Job
from jobhunter.sources import SourceFactory, SourceSpec
from jobhunter.sources.ats import AshbySource, GreenhouseSource, LeverSource
from jobhunter.sources.base import JobSource


def test_factory_creates_registered_kinds():
    src = SourceFactory.create(SourceSpec("greenhouse", "stripe"), http=None)
    assert isinstance(src, GreenhouseSource) and src.arg == "stripe" and src.kind == "greenhouse"
    assert {"greenhouse", "lever", "ashby", "workday", "deshaw"} <= set(SourceFactory.kinds())


def test_factory_rejects_unknown_and_duplicate_kinds():
    with pytest.raises(ValueError):
        SourceFactory.create(SourceSpec("nope"), http=None)
    with pytest.raises(ValueError):
        SourceFactory.register("greenhouse")(type("Dup", (JobSource,), {"_fetch": lambda self: []}))


def test_parsers_with_sample_payloads():
    gh = GreenhouseSource("x", FakeHttp({"https://boards-api": {"jobs": [
        {"id": 5, "title": "SWE", "location": {"name": "Pune"}, "absolute_url": "u"}]}}))
    assert gh.fetch_jobs()[0] == Job("5", "SWE", "Pune", "u")
    lever = LeverSource("x", FakeHttp({"https://api.lever.co": [
        {"id": "abc", "text": "SWE", "categories": {"location": "Bengaluru"}, "hostedUrl": "u"}]}))
    assert lever.fetch_jobs()[0].id == "abc"
    ashby = AshbySource("x", FakeHttp({"https://api.ashbyhq.com": {"jobs": [
        {"id": "z", "title": "SWE", "location": "Bengaluru", "jobUrl": "u", "secondaryLocations": [{"location": "Pune"}],
         "descriptionPlain": "3+ years of experience"}]}}))
    jobs = ashby.fetch_jobs()
    assert "Pune" in jobs[0].location
    assert ashby.description(jobs[0]) == "3+ years of experience"


def test_fetch_normalises_whitespace():
    src = StubSource(script=[[Job("1", " SWE\n II ", "Bangalore,\n  India", "u")]])
    j = src.fetch_jobs()[0]
    assert j.title == "SWE II" and j.location == "Bangalore, India"


def test_base_source_has_no_description():
    assert StubSource(script=[[]]).description(job(1)) == ""


def test_company_falls_through_to_next_working_source():
    c = company("A", ("lever", "bad"), ("ashby", "good"))
    built = {"bad": StubSource("bad", script=[None]), "good": StubSource("good", script=[[job(1)]])}
    src, jobs = c.open_roles(lambda spec: built[spec.arg])
    assert src.arg == "good" and len(jobs) == 1


def test_company_tries_remembered_source_first():
    c = company("A", ("lever", "a"), ("ashby", "b"))
    assert c.ordered_sources(SourceSpec("ashby", "b"))[0] == SourceSpec("ashby", "b")


def test_company_with_no_working_source_raises():
    c = company("A", ("lever", "a"))
    with pytest.raises(SourceUnavailable):
        c.open_roles(lambda spec: StubSource(script=[[]]))
    assert not Company("Uber").monitored


def test_workday_retries_429_then_succeeds_and_pauses_between_pages():
    import requests
    from jobhunter.sources.ats import WorkdaySource

    class Resp:
        def __init__(self, code, headers=None):
            self.status_code, self.headers = code, headers or {}

    class Http:
        def __init__(self):
            self.calls = 0

        def post_json(self, url, payload, **kw):
            self.calls += 1
            if self.calls == 1:
                raise requests.HTTPError(response=Resp(429, {"Retry-After": "3"}))
            return {"jobPostings": [{"externalPath": "/job/x", "title": "Engineer", "locationsText": "Bengaluru"}]}

    waits = []
    http = Http()
    jobs = WorkdaySource("t|wd1|s", http, pause=waits.append).fetch_jobs()
    assert len(jobs) == 1 and http.calls == 2 and waits == [3.0]


def test_workday_gives_up_after_retries_on_persistent_429():
    import requests
    from jobhunter.sources.ats import WorkdaySource

    class Http:
        def post_json(self, url, payload, **kw):
            raise requests.HTTPError(response=type("R", (), {"status_code": 429, "headers": {}})())

    waits = []
    with pytest.raises(requests.HTTPError):
        WorkdaySource("t|wd1|s", Http(), pause=waits.append).fetch_jobs()
    assert waits == list(WorkdaySource.RETRY_WAITS)


def test_atlassian_accepts_wrapped_listings_and_falls_back_to_page():
    from jobhunter.sources.company_sites import AtlassianSource
    wrapped = FakeHttp({"https://www.atlassian.com/endpoint": {"data": {"listings": [
        {"id": 7, "title": "Backend Engineer", "locations": ["Bengaluru"], "applyUrl": "u"}]}}})
    assert AtlassianSource("", wrapped).fetch_jobs()[0].id == "7"
    page = ('<a href="/company/careers/details/42">Software Engineer</a>'
            '<a href="/company/careers/details/42">dup</a>')
    fallback = FakeHttp({"https://www.atlassian.com/endpoint": []}, {"https://www.atlassian.com/company": page})
    jobs = AtlassianSource("", fallback).fetch_jobs()
    assert [j.id for j in jobs] == ["42"]


def _http_error(code):
    import requests
    return requests.HTTPError(response=type("R", (), {"status_code": code, "headers": {}})())


def _workday_page(n, start=0, **extra):
    return {"jobPostings": [{"externalPath": f"/job/{start + i}", "title": "Engineer", "locationsText": "Pune"}
                            for i in range(n)], **extra}


def test_workday_filters_by_india_when_the_tenant_offers_it():
    from jobhunter.sources.ats import WorkdaySource
    facets = [{"facetParameter": "locationMainGroup", "values": [
        {"facetParameter": "locationHierarchy1", "values": [
            {"descriptor": "United States", "id": "us"}, {"descriptor": "India", "id": "in"}]}]}]
    sent = []

    class Http:
        def post_json(self, url, payload, **kw):
            sent.append(payload)
            return _workday_page(20, facets=facets) if not payload["appliedFacets"] else _workday_page(3, start=100)

    jobs = WorkdaySource("t|wd1|s", Http(), pause=lambda s: None).fetch_jobs()
    assert [j.id for j in jobs] == ["/job/100", "/job/101", "/job/102"]
    assert sent[1]["appliedFacets"] == {"locationHierarchy1": ["in"]} and sent[1]["offset"] == 0


def test_workday_keeps_pages_already_read_when_a_later_one_is_refused():
    from jobhunter.sources.ats import WorkdaySource

    class Http:
        def post_json(self, url, payload, **kw):
            if payload["offset"]:
                raise _http_error(429)
            return _workday_page(20)

    assert len(WorkdaySource("t|wd1|s", Http(), pause=lambda s: None).fetch_jobs()) == 20


def test_eightfold_reads_past_forty_jobs_and_keeps_partial_results():
    from jobhunter.sources.ats import EightfoldSource

    class Http:
        def __init__(self, fail_at=None):
            self.fail_at = fail_at

        def get_json(self, url, params, **kw):
            start = params["start"]
            if start == self.fail_at:
                raise _http_error(429)
            return {"data": {"positions": [{"id": i, "name": "SWE", "locations": ["India"]}
                                           for i in range(start, min(start + 10, 82))]}}

    assert len(EightfoldSource("h|d|India", Http(), pause=lambda s: None).fetch_jobs()) == 82
    assert len(EightfoldSource("h|d|India", Http(fail_at=30), pause=lambda s: None).fetch_jobs()) == 30


def test_talentbrew_parses_the_result_list():
    from jobhunter.sources.ats import TalentBrewSource
    html = ('<li><a href="/en/job/bengaluru/swe/47263/9" data-job-id="9"><h2>Software Engineer</h2>'
            '<span class="section29__result-location newLoc">Bangalore, India</span></a></li>')
    jobs = TalentBrewSource("jobs.x.com|47263|India", FakeHttp({"https://jobs.x.com": {"results": html}})).fetch_jobs()
    assert jobs == [Job("9", "Software Engineer", "Bangalore, India", "https://jobs.x.com/en/job/bengaluru/swe/47263/9")]


def test_http_client_does_not_retry_posts():
    from jobhunter.core.http import HttpClient
    assert "POST" not in HttpClient().session.get_adapter("https://x.com").max_retries.allowed_methods


def test_page_description_prefers_job_posting_and_ignores_empty_shells():
    from jobhunter.core.text import page_description
    ld = '<script type="application/ld+json">{"@type": "JobPosting", "description": "&lt;p&gt;%s&lt;/p&gt;"}</script>'
    assert page_description(ld % ("Java, 2+ years. " * 30) + "menu").startswith("Java, 2+ years.")
    body = "<main>" + "Security role, 3 years of experience. " * 30 + "</main>"
    assert page_description(ld % "Test" + body).startswith("Security role")
    assert page_description("<html><body><div id='app'></div><nav>Jobs</nav></body></html>") == ""
    assert "experience" in page_description("<main>" + "Backend role, 3 years of experience. " * 30 + "</main>")


def test_workday_description_names_the_locations():
    from jobhunter.sources.ats import WorkdaySource

    class Http:
        def get_json(self, url, **kw):
            assert url == "https://t.wd1.myworkdayjobs.com/wday/cxs/t/s/job/x_1"
            return {"jobPostingInfo": {"jobDescription": "<p>Java</p>", "location": "India, Pune",
                                       "additionalLocations": ["India, Bengaluru"]}}

    job = Job("/job/x_1", "Engineer", "2 Locations", "u")
    src = WorkdaySource("t|wd1|s", Http(), pause=lambda s: None)
    assert src.description(job) == "Java" and src.location(job) == "India, Pune; India, Bengaluru"


def test_refused_site_is_not_asked_again_in_the_same_run():
    import requests

    from jobhunter.sources.ats import EightfoldSource
    calls = []

    class Http:
        def get_json(self, url, **kw):
            calls.append(url)
            resp = requests.Response()
            resp.status_code = 429
            raise requests.HTTPError("429", response=resp)

    src = EightfoldSource("h|d|India", Http(), pause=lambda s: None)
    job = Job("1", "Engineer", "India", "u")
    assert src.description(job) == "" and src.description(job) == "" and len(calls) == 1


def test_talentbrew_description_comes_from_the_posting_block():
    from jobhunter.sources.ats import TalentBrewSource
    page = "<header>menu<main><div class='ats-description'><p>" + "Java and Python. " * 30 + "</p></div></main>"
    src = TalentBrewSource("h|1|India", FakeHttp(text_by_url={"https://h/": page}))
    assert src.description(Job("1", "Engineer", "India", "https://h/j")).startswith("Java and Python.")
