from extractor import parse_listings, parse_job_detail, extract_job_id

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
    assert [j["job_id"] for j in jobs] == ["4473206111", "123456789"]
    assert jobs[0]["title"] == "Backend Engineer" and jobs[0]["posted_at"] == "2026-12-09"
    assert jobs[0]["apply_url"].endswith("4473206111")


def test_slugless_url_id():
    assert extract_job_id(type("C", (), {"get": lambda *a: "", "find": lambda *a, **k: None})(),
                          "https://in.linkedin.com/jobs/view/4473206111") == "4473206111"


def test_detail_and_closed():
    ok = parse_job_detail('<div class="show-more-less-html__markup">Line1<br>3+ years</div>')
    assert "3+ years" in ok["description"] and not ok["closed"]
    closed = parse_job_detail('<div class="show-more-less-html__markup">x</div><figure class="closed-job"></figure>')
    assert closed["closed"]
    assert parse_job_detail("<p>No longer accepting applications</p>")["closed"]
