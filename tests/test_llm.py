import pytest

import llm
from llm import parse_json_object, chat_json, LLMError, RateLimited


def test_parse_fenced_and_chatter():
    assert parse_json_object('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json_object('Sure! {"a": 2} hope that helps') == {"a": 2}
    with pytest.raises(Exception):
        parse_json_object("")


class _Err(Exception):
    status_code = 429


def _fake(monkeypatch, behaviours):
    calls = []

    class Completions:
        def create(self, **kw):
            calls.append(kw["model"])
            b = behaviours.pop(0)
            if isinstance(b, Exception):
                raise b
            msg = type("M", (), {"content": b})
            return type("R", (), {"choices": [type("C", (), {"message": msg})]})

    client = type("C", (), {"chat": type("Ch", (), {"completions": Completions()})})
    monkeypatch.setattr(llm, "get_client", lambda: client)
    return calls


def test_all_429_raises_ratelimited(monkeypatch):
    _fake(monkeypatch, [_Err("rl")] * 4)
    with pytest.raises(RateLimited):
        chat_json("x", sleep=lambda s: None)


def test_falls_back_to_second_model(monkeypatch):
    calls = _fake(monkeypatch, [_Err("rl"), _Err("rl"), '{"score": 5}'])
    assert chat_json("x", sleep=lambda s: None) == {"score": 5}
    assert calls[-1] == llm.DEFAULT_MODELS[1]


def test_bad_json_is_llm_error_not_rate_limit(monkeypatch):
    _fake(monkeypatch, ["nope"] * 4)
    with pytest.raises(LLMError) as ei:
        chat_json("x", sleep=lambda s: None)
    assert not isinstance(ei.value, RateLimited)
