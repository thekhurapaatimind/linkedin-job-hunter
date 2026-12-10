import evaluator
from evaluator import normalize_result, evaluate_job, _to_int


def test_to_int_variants():
    assert _to_int("85/100") == 85 and _to_int(84.7) == 84 and _to_int(None) == 0 and _to_int(True) == 0


def test_caps_bind_headline_score():
    assert normalize_result({"score": 90, "experience_fit": "FAIL"})["score"] <= 45
    assert normalize_result({"score": 90, "tech_stack_fit": "POOR"})["score"] <= 60
    r = normalize_result({"score": 92, "experience_fit": "BORDERLINE_PASS", "verdict": "STRONG_MATCH"})
    assert r["score"] == 84 and r["verdict"] == "MODERATE_MATCH"


def test_string_score_no_longer_crashes_threshold_compare():
    r = normalize_result({"score": "88", "matching_highlights": "one", "tailored_pitch_bullets": None})
    assert r["score"] == 88 and r["matching_highlights"] == ["one"] and r["tailored_pitch_bullets"] == []


def test_prefilter_skips_llm(monkeypatch):
    monkeypatch.setattr(evaluator, "chat_json", lambda *a, **k: (_ for _ in ()).throw(AssertionError("LLM called")))
    assert evaluate_job("p", "Engineering Manager", "Stripe", "x")["score"] <= 30


def test_llm_path(monkeypatch):
    monkeypatch.setattr(evaluator, "chat_json", lambda p, **k: {"score": 88, "verdict": "STRONG_MATCH"})
    assert evaluate_job("p", "Backend Engineer", "Stripe", "3+ years")["score"] == 88
