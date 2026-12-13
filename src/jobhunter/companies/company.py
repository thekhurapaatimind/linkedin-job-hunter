"""A target company and how its open roles are found.

Each company lists candidate sources in priority order. ``Company.open_roles`` tries them in turn
(remembered working source first) and returns the first that yields jobs, so a wrong guess costs one extra
request instead of a silent gap.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

from jobhunter.core.errors import SourceUnavailable
from jobhunter.core.models import Job
from jobhunter.sources.base import JobSource, SourceSpec

SourceBuilder = Callable[[SourceSpec], JobSource]


@dataclass(frozen=True)
class Company:
    name: str
    sources: Tuple[SourceSpec, ...] = field(default_factory=tuple)
    note: str = ""

    @property
    def monitored(self) -> bool:
        return bool(self.sources)

    def ordered_sources(self, preferred: Optional[SourceSpec] = None) -> List[SourceSpec]:
        order = list(self.sources)
        if preferred in order:
            order.remove(preferred)
            order.insert(0, preferred)
        return order

    def open_roles(self, build: SourceBuilder,
                   preferred: Optional[SourceSpec] = None) -> Tuple[JobSource, List[Job]]:
        errors = []
        for spec in self.ordered_sources(preferred):
            source = build(spec)
            try:
                jobs = source.fetch_jobs()
            except Exception as exc:  # noqa: BLE001 - 404 for a wrong slug, network error, bad JSON
                errors.append(f"{spec.kind}: {type(exc).__name__} {str(exc)[:80]}")
                continue
            if jobs:
                return source, jobs
            errors.append(f"{spec.kind}: returned 0 jobs")
        raise SourceUnavailable("no working source - " + "; ".join(errors))


def company(name: str, *sources: Sequence[str], note: str = "") -> Company:
    """Compact constructor used by the catalog: ``company("Stripe", ("greenhouse", "stripe"))``."""
    return Company(name, tuple(SourceSpec(*s) for s in sources), note)
