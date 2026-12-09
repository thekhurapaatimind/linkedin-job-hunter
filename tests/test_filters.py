from filters import (fast_reject, title_reject_reason, blocked_company_reason, stated_minimum_years,
                     experience_reject_reason)


def test_keeps_sde2_and_senior_titles():
    for t in ("Software Engineer II", "SDE 2", "Senior Software Engineer", "Backend Engineer"):
        assert title_reject_reason(t) is None, t


def test_rejects_leadership_and_wrong_function():
    for t in ("Staff Software Engineer", "Engineering Manager", "Principal Engineer", "SDET", "Frontend Engineer"):
        assert title_reject_reason(t), t


def test_rejects_services_and_own_employer():
    assert blocked_company_reason("Infosys Ltd")
    assert blocked_company_reason("Oracle")
    assert blocked_company_reason("Stripe") is None


def test_company_blocklist_env(monkeypatch):
    monkeypatch.setenv("BLOCKED_COMPANIES", "Acme Corp")
    assert blocked_company_reason("Acme Corp India")


def test_experience_bounds():
    assert stated_minimum_years("5+ years of experience in Java") == [5]
    assert stated_minimum_years("3-5 years experience") == [3]
    assert experience_reject_reason("Requires 6+ years of experience") is not None
    assert experience_reject_reason("2-4 years of experience") is None
    # company blurb must not count
    assert experience_reject_reason("We were founded 12 years ago. 2+ years of experience needed.") is None


def test_fast_reject_returns_shape():
    r = fast_reject("Engineering Manager", "Stripe")
    assert r["score"] <= 30 and r["target_category"] == "REJECT"
    assert fast_reject("Backend Engineer", "Stripe", "3+ years experience") is None
