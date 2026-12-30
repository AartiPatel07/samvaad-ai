"""Limit how often each user may call the expensive endpoints."""

from supabase import Client

from app.db.store import StoreError, _execute


class RateLimitError(RuntimeError):
    """Raised when a limit is reached."""

    def __init__(self, retry_after: int) -> None:
        super().__init__(f"Too many requests. Try again in {describe(retry_after)}.")
        self.retry_after = retry_after


def describe(seconds: int) -> str:
    """Turn a number of seconds into words for the user."""
    if seconds < 90:
        return f"{seconds} seconds"
    if seconds < 5400:
        return f"{round(seconds / 60)} minutes"
    return f"{round(seconds / 3600)} hours"


def consume(client: Client, action: str) -> None:
    """Count one use of `action` for the user of this client.

    The count is kept in the database because a serverless app may run as many
    separate processes, each with its own memory.

    Raises:
        RateLimitError: If the user, or all users together, reached a limit.
        StoreError: If the check cannot be made. Nothing is allowed then.
    """
    wait = _execute(
        client.rpc("consume_rate_limit", {"p_action": action}), "check the rate limit"
    )
    if not isinstance(wait, int):
        raise StoreError("Could not check the rate limit: unexpected response.")
    if wait > 0:
        raise RateLimitError(wait)
