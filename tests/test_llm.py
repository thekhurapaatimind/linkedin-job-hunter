import pytest

from fakes import ScriptedLLM
from jobhunter.config.settings import Settings
from jobhunter.llm import FallbackLLM, LLMError, RateLimited, parse_json_object
from jobhunter.llm.claude import AnthropicApiClient, ClaudeCliClient
from jobhunter.llm.factory import scoring_llm
from jobhunter.llm.openai_compatible import OpenAICompatibleModel


def test_parse_fenced_and_chatter():
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_object('Sure! {"a": 2} hope that helps') == {"a": 2}
    with pytest.raises(ValueError):
        parse_json_object("")


class _Err(Exception):
    status_code = 429


def _sdk(behaviours):
    class Completions:
        def create(self, **kw):
            b = behaviours.pop(0)
            if isinstance(b, Exception):
                raise b
            msg = type("M", (), {"content": b})
            return type("R", (), {"choices": [type("C", (), {"message": msg})]})

    return type("SDK", (), {"chat": type("Chat", (), {"completions": Completions()})})


def _model(behaviours, name="m"):
    return OpenAICompatibleModel(name, sdk_client=_sdk(behaviours), sleep=lambda s: None)


def test_single_model_rate_limited():
    with pytest.raises(RateLimited):
        _model([_Err("rl"), _Err("rl")]).complete_json("x")


def test_bad_json_is_llm_error_not_rate_limit():
    with pytest.raises(LLMError) as ei:
        _model(["nope", "nope"]).complete_json("x")
    assert not isinstance(ei.value, RateLimited)


def test_fallback_uses_second_model_after_429s():
    llm = FallbackLLM([_model([_Err("rl"), _Err("rl")], "big"), _model(['{"score": 5}'], "small")])
    assert llm.complete_json("x") == {"score": 5}


def test_fallback_raises_ratelimited_only_when_last_failure_is_429():
    with pytest.raises(RateLimited):
        FallbackLLM([ScriptedLLM(LLMError("bad")), ScriptedLLM(RateLimited("429"))]).complete_json("x")
    with pytest.raises(LLMError) as ei:
        FallbackLLM([ScriptedLLM(RateLimited("429")), ScriptedLLM(LLMError("bad"))]).complete_json("x")
    assert not isinstance(ei.value, RateLimited)


def test_missing_key_is_llm_error():
    with pytest.raises(LLMError):
        OpenAICompatibleModel("m").complete_json("x")


def test_claude_cli_parses_output_and_hides_api_key(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "should-not-leak")
    seen = {}

    def runner(cmd, env, **kw):
        seen.update(cmd=cmd, env=env)
        return type("P", (), {"returncode": 0, "stdout": '{"score": 77}', "stderr": ""})

    assert ClaudeCliClient("tok", "claude-sonnet-5-5", runner=runner).complete_json("hi") == {"score": 77}
    assert seen["cmd"][:3] == ["claude", "-p", "hi"] and "ANTHROPIC_API_KEY" not in seen["env"]
    assert seen["env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "tok"


def test_scoring_llm_prefers_subscription_token():
    s = Settings(claude_oauth_token="t", anthropic_api_key="k")
    assert isinstance(scoring_llm(s, which=lambda b: "/usr/bin/claude"), ClaudeCliClient)
    assert isinstance(scoring_llm(s, which=lambda b: None), AnthropicApiClient)
    assert scoring_llm(Settings()) is None
