"""Career-watcher memory (``data/career_state.json``): which roles were already seen, per company.

Format, kept compatible with older runs::

    {"companies": {"Stripe": {"seen": {"<job id>": "<first seen ISO time>"}, "fails": 0,
                              "source": ["greenhouse", "stripe"], "initialized": true}}}
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, Iterable, Optional

from jobhunter.sources.base import SourceSpec


@dataclass
class CompanyWatchState:
    seen: Dict[str, str] = field(default_factory=dict)
    fails: int = 0
    source: Optional[SourceSpec] = None
    initialized: bool = False

    def prune(self, current_ids: Iterable[str], now: datetime, keep_days: int) -> None:
        """Forget roles that disappeared from the board more than ``keep_days`` ago."""
        cutoff = (now - timedelta(days=keep_days)).isoformat()
        current = set(current_ids)
        self.seen = {i: ts for i, ts in self.seen.items() if i in current or ts >= cutoff}

    def to_dict(self) -> dict:
        d = {"seen": self.seen, "fails": self.fails}
        if self.source:
            d["source"] = [self.source.kind, self.source.arg]
        if self.initialized:
            d["initialized"] = True
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "CompanyWatchState":
        src = d.get("source")
        return cls(seen=dict(d.get("seen", {})), fails=int(d.get("fails", 0)),
                   source=SourceSpec(*src) if src else None, initialized=bool(d.get("initialized")))


@dataclass
class WatchState:
    companies: Dict[str, CompanyWatchState] = field(default_factory=dict)

    def for_company(self, name: str) -> CompanyWatchState:
        return self.companies.setdefault(name, CompanyWatchState())


class JsonWatchStateStore:
    def __init__(self, path: str):
        self.path = path

    def load(self) -> WatchState:
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return WatchState()
        return WatchState({n: CompanyWatchState.from_dict(c) for n, c in raw.get("companies", {}).items()})

    def save(self, state: WatchState) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"companies": {n: c.to_dict() for n, c in state.companies.items()}}, f, indent=1,
                      sort_keys=True)
