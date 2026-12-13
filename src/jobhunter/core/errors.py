class LLMError(Exception):
    """The model call failed or returned something unusable. Safe to skip the current item."""


class RateLimited(LLMError):
    """Every model was rate limited. Stop the run; unfinished items are retried next run."""


class SourceUnavailable(Exception):
    """No configured source for a company returned jobs."""
