class PipelineError(Exception):
    """Base class."""


class TransientFetchError(PipelineError):
    """Worth retrying later (timeouts, 5xx, rate limits)."""


class BlockedError(TransientFetchError):
    """403/429 or a bot-challenge page. Retried with exponential backoff."""


class PermanentFetchError(PipelineError):
    """Retrying will not help (404, ...)."""


class ParseError(PipelineError):
    """Page was fetched but did not contain what we expect."""
