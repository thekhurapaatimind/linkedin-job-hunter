"""Career-page sources.

``JobSource`` is the interface every extractor implements (Greenhouse, Lever, Workday, a company's own API...).
``SourceFactory`` maps a kind string to its class, so a company is described by data, e.g.
``SourceSpec("greenhouse", "stripe")``, and adding a new ATS is one new subclass with
``@SourceFactory.register("name")``; nothing else changes (Open/Closed).
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable, ClassVar, Dict, List, Type

from jobhunter.core.http import HttpClient
from jobhunter.core.models import Job
from jobhunter.core.text import page_description


@dataclass(frozen=True)
class SourceSpec:
    kind: str
    arg: str = ""

    def __str__(self) -> str:
        return f"{self.kind}:{self.arg}" if self.arg else self.kind


class JobSource(ABC):
    """Template method: ``fetch_jobs`` = ``_fetch`` (subclass) + normalisation (here)."""

    kind: ClassVar[str] = ""
    # True when descriptions come from an open API that never refuses us, so every match can be read and scored.
    open_descriptions: ClassVar[bool] = False

    def __init__(self, arg: str, http: HttpClient):
        self.arg = arg
        self.http = http
        self._refused = False

    def fetch_jobs(self) -> List[Job]:
        return [job.normalized() for job in self._fetch()]

    @abstractmethod
    def _fetch(self) -> List[Job]:
        """All open roles the source lists (unfiltered)."""

    def description(self, job: Job) -> str:
        """Plain-text job description, or '' when it cannot be read (the row then stays unscored).

        Once a site refuses a request it is left alone for the rest of the run.
        """
        if self._refused:
            return ""
        try:
            return self._description(job)
        except Exception as exc:  # noqa: BLE001 - a missing description only means no score
            status = getattr(getattr(exc, "response", None), "status_code", None)
            self._refused = status in (403, 429)
            print(f"[Description] {self.kind} / {job.title}: {exc}"[:200])
            return ""

    def _description(self, job: Job) -> str:
        """Default: read the public job page. Sources with a description endpoint override this."""
        return page_description(self.http.get_text(job.url)) if job.url else ""

    def location(self, job: Job) -> str:
        """The job's location; sources that only learn the full list with the description override this."""
        return job.location


class SourceFactory:
    _registry: ClassVar[Dict[str, Type[JobSource]]] = {}

    @classmethod
    def register(cls, kind: str) -> Callable[[Type[JobSource]], Type[JobSource]]:
        def decorator(source_cls: Type[JobSource]) -> Type[JobSource]:
            if kind in cls._registry:
                raise ValueError(f"source kind '{kind}' registered twice")
            source_cls.kind = kind
            cls._registry[kind] = source_cls
            return source_cls
        return decorator

    @classmethod
    def create(cls, spec: SourceSpec, http: HttpClient) -> JobSource:
        try:
            return cls._registry[spec.kind](spec.arg, http)
        except KeyError:
            raise ValueError(f"unknown source kind '{spec.kind}' (known: {cls.kinds()})") from None

    @classmethod
    def kinds(cls) -> List[str]:
        return sorted(cls._registry)
