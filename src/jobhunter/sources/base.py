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


@dataclass(frozen=True)
class SourceSpec:
    kind: str
    arg: str = ""

    def __str__(self) -> str:
        return f"{self.kind}:{self.arg}" if self.arg else self.kind


class JobSource(ABC):
    """Template method: ``fetch_jobs`` = ``_fetch`` (subclass) + normalisation (here)."""

    kind: ClassVar[str] = ""

    def __init__(self, arg: str, http: HttpClient):
        self.arg = arg
        self.http = http

    def fetch_jobs(self) -> List[Job]:
        return [job.normalized() for job in self._fetch()]

    @abstractmethod
    def _fetch(self) -> List[Job]:
        """All open roles the source lists (unfiltered)."""

    def description(self, job: Job) -> str:
        """Plain-text job description, or '' when the source has no description endpoint."""
        return ""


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
