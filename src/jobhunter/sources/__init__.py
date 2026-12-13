"""Importing this package registers every source kind with ``SourceFactory``."""
from jobhunter.sources import ats, company_sites  # noqa: F401  (registration side effect)
from jobhunter.sources.base import JobSource, SourceFactory, SourceSpec

__all__ = ["JobSource", "SourceFactory", "SourceSpec"]
