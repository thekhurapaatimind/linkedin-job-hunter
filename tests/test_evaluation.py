from fakes import FailingLLM, ScriptedLLM, job
from jobhunter.config.candidates import AAYUSHI, ABHINAV
from jobhunter.core.errors import LLMError
from jobhunter.core.models import HiringPost, JobPosting, Verdict
from jobhunter.evaluation import JobEvaluator, MatchScorer, PostEvaluator, looks_like_hiring_post, to_evaluation
from jobhunter.evaluation.coerce import to_int
from jobhunter.screening import CompanyBlocklistRule, ScreeningChain


def posting(title="Backend Engineer", company="Stripe"):
    return JobPosting("1", title, company, "Bengaluru", "https://x/1")


def test_to_int_variants():
    assert to_int("85/100") == 85 and to_int(84.7) == 84 and to_int(None) == 0 and to_int(True) == 0


def test_caps_bind_headline_score():
    assert to_evaluation({"score": 90, "experience_fit": "FAIL"}).score <= 45
    assert to_evaluation({"score": 90, "tech_stack_fit": "POOR"}).score <= 60
    ev = to_evaluation({"score": 92, "experience_fit": "BORDERLINE_PASS", "verdict": "STRONG_MATCH"})
    assert ev.score == 84 and ev.verdict is Verdict.MODERATE


def test_loose_fields_are_coerced():
    ev = to_evaluation({"score": "88", "matching_highlights": "one", "tailored_pitch_bullets": None})
    assert ev.score == 88 and ev.highlights == ["one"] and ev.pitch_bullets == []


def test_prescreen_skips_llm():
    ev = JobEvaluator(FailingLLM(), ScreeningChain.default(), AAYUSHI).evaluate(posting("Engineering Manager"), "x")
    assert ev.score <= 30 and ev.target_category == "REJECT"


def test_llm_path_uses_candidate_profile():
    llm = ScriptedLLM({"score": 88, "verdict": "STRONG_MATCH"})
    ev = JobEvaluator(llm, ScreeningChain.default(), AAYUSHI).evaluate(posting(), "3+ years")
    assert ev.score == 88 and ev.verdict is Verdict.STRONG
    assert "Aayushi Choubey" in llm.prompts[0] and "<<<JOB_DESCRIPTION" in llm.prompts[0]


def test_hiring_intent():
    assert looks_like_hiring_post("We're hiring SDE 2 Java engineers in Bangalore")
    assert not looks_like_hiring_post("Excited to share I completed my AWS certification")


def _post(text):
    return HiringPost("1", "Jane Doe", "https://x", text)


def test_non_hiring_post_costs_no_llm_call():
    assert PostEvaluator(FailingLLM(), AAYUSHI, CompanyBlocklistRule()).evaluate(_post("Proud of my team")).score == 0


def test_blocked_company_post_is_capped():
    ev = PostEvaluator(ScriptedLLM({"score": 90, "verdict": "STRONG_MATCH"}), AAYUSHI, CompanyBlocklistRule()) \
        .evaluate(_post("Infosys is hiring backend engineers"))
    assert ev.score == 40 and "Company Filter" in ev.rejection_reason


def test_match_scorer():
    scorer = MatchScorer(ScriptedLLM({"score": "81", "min_years": 3, "reason": "Spark match"}), ABHINAV)
    res = scorer.score("Databricks", job(1), "3+ years experience")
    assert (res.score, res.min_years, res.reason) == (81, 3, "Spark match")
    assert scorer.score("Databricks", job(1), "") is None                       # no description, no call
    assert MatchScorer(None, ABHINAV).score("A", job(1), "jd") is None           # scoring disabled
    assert MatchScorer(ScriptedLLM(LLMError("x")), ABHINAV).score("A", job(1), "jd") is None
