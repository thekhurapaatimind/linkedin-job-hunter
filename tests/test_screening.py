from jobhunter.core.models import Job
from jobhunter.screening import CompanyBlocklistRule, ExperienceRule, Role, RoleMatcher, ScreeningChain, TitleRule


def test_keeps_sde2_and_senior_titles():
    for t in ("Software Engineer II", "SDE 2", "Senior Software Engineer", "Backend Engineer"):
        assert TitleRule().reason(Role(t, "Stripe")) is None, t


def test_rejects_leadership_and_wrong_function():
    for t in ("Staff Software Engineer", "Engineering Manager", "Principal Engineer", "SDET", "Frontend Engineer"):
        assert TitleRule().reason(Role(t, "Stripe")), t


def test_rejects_services_and_own_employer():
    rule = CompanyBlocklistRule()
    assert rule.reason(Role("", "Infosys Ltd"))
    assert rule.reason(Role("", "Oracle"))
    assert rule.reason(Role("", "Stripe")) is None
    assert CompanyBlocklistRule(["Acme Corp"]).reason(Role("", "Acme Corp India"))


def test_experience_bounds():
    assert ExperienceRule.stated_minimums("5+ years of experience in Java") == [5]
    assert ExperienceRule.stated_minimums("3-5 years experience") == [3]
    rule = ExperienceRule(5)
    assert rule.reason(Role("", "", "Requires 6+ years of experience"))
    assert rule.reason(Role("", "", "2-4 years of experience")) is None
    assert rule.reason(Role("", "", "We were founded 12 years ago. 2+ years of experience needed.")) is None


def test_chain_stops_at_first_rejection_with_its_score():
    chain = ScreeningChain.default()
    r = chain.first_rejection(Role("Engineering Manager", "Infosys"))
    assert r.score == 20 and r.reason.startswith("Title")
    assert chain.first_rejection(Role("Backend Engineer", "Stripe", "3+ years experience")) is None


def test_title_matching():
    good = ["Software Engineer II", "Senior Software Engineer", "Backend Engineer", "SDE 2", "Member of Technical Staff",
            "Senior Member Tech", "Site Reliability Engineer", "Data Engineer", "Software Development Engineer",
            "Senior Member, Tech or Lead Tech (GAI Tech)"]
    bad = ["Engineering Manager", "Staff Software Engineer", "Principal Engineer", "Software Engineer Intern",
           "Sales Engineer", "QA Engineer", "Data Scientist", "Product Manager", "Lead Software Engineer",
           "Solutions Engineer", "Hardware Engineer", "Lead, Tech (Trading Systems)"]
    assert [t for t in good if not RoleMatcher.title_matches(t)] == []
    assert [t for t in bad if RoleMatcher.title_matches(t)] == []


def test_location_matching_and_alert_focus():
    india = RoleMatcher()
    assert india.location_matches("Hyderabad, Telangana") and india.location_matches("") \
        and india.location_matches("2 Locations")
    assert not india.location_matches("San Jose, California")
    assert RoleMatcher(all_locations=True).location_matches("San Francisco, CA")
    for loc in ("Bengaluru, India", "Remote - India", ""):
        assert india.wants_alert(Job("1", "SWE", loc))
    assert not india.wants_alert(Job("1", "SWE", "IN-Pune"))
    assert RoleMatcher(alert_all_cities=True).wants_alert(Job("1", "SWE", "IN-Pune"))


def test_stretch_flag():
    assert RoleMatcher.is_stretch("Senior Software Engineer")
    assert not RoleMatcher.is_stretch("Software Engineer II")
