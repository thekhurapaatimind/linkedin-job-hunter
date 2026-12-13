from jobhunter.linkedin.job_board import extract_job_id, parse_job_detail, parse_listings
from jobhunter.linkedin.posts import (BrowserPostSource, WebSearchPostSource, extract_post_id, post_sources)

CARD = """
<ul><li><div class="base-card" data-entity-urn="urn:li:jobPosting:4473206111">
<a class="base-card__full-link" href="https://in.linkedin.com/jobs/view/4473206111?trk=x"></a>
<h3 class="base-search-card__title"> Backend Engineer </h3>
<h4 class="base-search-card__subtitle"><a>Stripe</a></h4>
<span class="job-search-card__location">Bengaluru</span>
<time datetime="2026-12-09">1 hour ago</time></div></li>
<li><a class="base-card__full-link" href="https://in.linkedin.com/jobs/view/software-engineer-ii-at-acme-123456789?x=1"></a>
<h3 class="base-search-card__title">SWE II</h3><h4 class="base-search-card__subtitle">Acme</h4></li>
<li><h3 class="base-search-card__title">no link</h3></li></ul>
"""


def test_parse_listings():
    jobs = parse_listings(CARD)
    assert [j.job_id for j in jobs] == ["4473206111", "123456789"]
    assert jobs[0].title == "Backend Engineer" and jobs[0].posted_at == "2026-12-09"
    assert jobs[0].apply_url.endswith("4473206111")


def test_slugless_url_id():
    card = type("C", (), {"get": lambda *a: "", "find": lambda *a, **k: None})()
    assert extract_job_id(card, "https://in.linkedin.com/jobs/view/4473206111") == "4473206111"


def test_detail_and_closed():
    ok = parse_job_detail('<div class="show-more-less-html__markup">Line1<br>3+ years</div>')
    assert "3+ years" in ok.description and not ok.closed
    assert parse_job_detail('<div class="show-more-less-html__markup">x</div><figure class="closed-job"></figure>').closed
    assert parse_job_detail("<p>No longer accepting applications</p>").closed


def test_post_ids_are_distinct_and_stable():
    a = extract_post_id("https://www.linkedin.com/posts/jane-doe_hiring-java-activity-7141234567890123456-AbCd")
    b = extract_post_id("https://www.linkedin.com/posts/john-roe_hiring-java-activity-7149999999999999999-AbCd")
    assert a == "7141234567890123456" and b != a
    assert extract_post_id("https://x.com/p/1") == extract_post_id("https://x.com/p/1?utm=1")


def test_parse_public_post_html():
    html = ('<meta property="og:title" content="Jane Doe on LinkedIn: We are hiring">'
            '<meta property="og:description" content="We are hiring SDE 2 Java engineers. Mail jane@corp.com with your CV today.">')
    p = WebSearchPostSource.parse_post_html("https://www.linkedin.com/posts/jane_x-activity-7141234567890123456-Ab", html)
    assert p.author == "Jane Doe" and p.extracted_contact == "jane@corp.com"
    assert WebSearchPostSource.parse_post_html(
        "u", '<meta property="og:title" content="Sign in"><meta property="og:description" content="short">') is None


def test_search_filters_non_post_urls(monkeypatch):
    import jobhunter.linkedin.posts as posts

    class R:
        def raise_for_status(self): pass
        def json(self):
            return {"web": {"results": [{"url": "https://www.linkedin.com/posts/a_b-activity-7141234567890123456-X?utm=1"},
                                        {"url": "https://www.linkedin.com/in/someone"}, {"url": "https://example.com"}]}}
    monkeypatch.setattr(posts.requests, "get", lambda *a, **k: R())
    assert WebSearchPostSource(brave_api_key="k").search_post_urls("q") == [
        "https://www.linkedin.com/posts/a_b-activity-7141234567890123456-X"]


def test_web_search_counts_failures(monkeypatch):
    import jobhunter.linkedin.posts as posts

    monkeypatch.setattr(posts.requests, "post", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("quota")))
    web = WebSearchPostSource(serper_api_key="k")
    assert web.search_post_urls("hiring java") == [] and web.all_failed


def test_post_source_selection():
    web_on, web_off, browser = WebSearchPostSource(brave_api_key="k"), WebSearchPostSource(), BrowserPostSource("")
    assert post_sources("auto", web_on, browser) == [web_on]
    assert post_sources("auto", web_off, browser) == [browser]
    assert post_sources("both", web_on, browser) == [web_on, browser]
    assert post_sources("web", web_off, browser) == []
