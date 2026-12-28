"""One HTTP client for every scraper: shared session, browser-like headers, retries with backoff on 429/5xx."""
from __future__ import annotations

from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/128.0.0.0 Safari/537.36")
DEFAULT_HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9",
                   "Accept": "application/json, text/html;q=0.9, */*;q=0.8"}


class HttpClient:
    def __init__(self, timeout: float = 25, retries: int = 3, session: Optional[requests.Session] = None):
        self.timeout = timeout
        self.session = session or requests.Session()
        # POST is left out: the only POST source (Workday) waits between its own retries, and retrying in both
        # places turned one refused request into 16.
        retry = Retry(total=retries, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504),
                      allowed_methods=("GET", "HEAD"), respect_retry_after_header=True, raise_on_status=False)
        self.session.mount("https://", HTTPAdapter(max_retries=retry))
        self.session.headers.update(DEFAULT_HEADERS)

    def get(self, url: str, **kw: Any) -> requests.Response:
        """Raw response, status not checked (callers that want to inspect it, e.g. LinkedIn 999)."""
        return self.session.get(url, timeout=kw.pop("timeout", self.timeout), **kw)

    def get_ok(self, url: str, **kw: Any) -> requests.Response:
        r = self.get(url, **kw)
        r.raise_for_status()
        return r

    def get_json(self, url: str, **kw: Any) -> Any:
        return self.get_ok(url, **kw).json()

    def get_text(self, url: str, **kw: Any) -> str:
        return self.get_ok(url, **kw).text

    def post_json(self, url: str, payload: Any, **kw: Any) -> Any:
        r = self.session.post(url, json=payload, timeout=kw.pop("timeout", self.timeout), **kw)
        r.raise_for_status()
        return r.json()
