"""Test doubles shared across the suite. Collaborators are injected, so no monkeypatching of modules is needed."""
from __future__ import annotations

from typing import Dict, List, Optional

from jobhunter.core.models import Job
from jobhunter.llm.base import LLMClient
from jobhunter.sources.base import JobSource


class ScriptedLLM(LLMClient):
    """Returns (or raises) the scripted responses in order."""

    def __init__(self, *responses):
        self.name = "scripted"
        self.responses = list(responses)
        self.prompts: List[str] = []

    def complete_json(self, prompt: str) -> dict:
        self.prompts.append(prompt)
        r = self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]
        if isinstance(r, Exception):
            raise r
        return r


class FailingLLM(LLMClient):
    name = "must-not-be-called"

    def complete_json(self, prompt: str) -> dict:
        raise AssertionError("LLM was called")


class FakeResponse:
    def __init__(self, data=None, text: str = "", status_code: int = 200):
        self._data, self.text, self.status_code = data, text, status_code

    def json(self):
        return self._data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeHttp:
    """Stands in for HttpClient; returns canned JSON / text per URL prefix."""

    def __init__(self, json_by_url: Optional[Dict[str, object]] = None, text_by_url: Optional[Dict[str, str]] = None):
        self.json_by_url = json_by_url or {}
        self.text_by_url = text_by_url or {}

    def _find(self, table, url):
        for prefix, value in table.items():
            if url.startswith(prefix):
                return value
        raise KeyError(url)

    def get_json(self, url, **kw):
        return self._find(self.json_by_url, url)

    def get_text(self, url, **kw):
        return self._find(self.text_by_url, url)


class StubSource(JobSource):
    """A source whose job list per call is scripted; ``None`` in the script means 'raise'."""

    def __init__(self, arg: str = "", http=None, script: Optional[List[Optional[List[Job]]]] = None):
        super().__init__(arg, http)
        self.script = list(script or [])
        self.kind = "stub"

    def _fetch(self) -> List[Job]:
        jobs = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if jobs is None:
            raise RuntimeError("down")
        return jobs


def job(i, title="Software Engineer II", loc="Bengaluru, India") -> Job:
    return Job(str(i), title, loc, f"https://x/{i}")
