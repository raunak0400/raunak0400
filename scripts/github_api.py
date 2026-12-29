"""
Small GitHub REST client shared by the profile card generators. Standard library only.

GitHub regularly refuses requests for reasons that fix themselves: secondary rate limits, the hourly
quota, 5xx replies, dropped connections. Those are retried after the wait GitHub asks for. A call
only gives up when retrying cannot help or the time budget runs out, and it does so by raising
ApiError, so the caller can fall back to the last known value.

Search API quota is 30 requests/minute with a token and 10/minute without one, so search calls
are paced to stay well under it.
"""
from __future__ import annotations

import http.client
import json
import os
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
TOKEN = os.environ.get("GITHUB_TOKEN")

SEARCH_PAUSE = 4.0 if TOKEN else 7.0    # seconds between search calls
MAX_ATTEMPTS = 5
BUDGET_SECONDS = 18 * 60                # for one whole run; keep below the workflow's timeout
MAX_GIVE_UPS = 3                        # calls in a row that gave up before GitHub counts as down

_started = time.monotonic()
_last_search = 0.0
_give_ups = 0


class ApiError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def warn(message: str) -> None:
    """Print a message that GitHub Actions shows as a warning on the run page."""
    print("::warning::" + message.replace("\r", " ").replace("\n", " "), flush=True)


def _retry_wait(exc: urllib.error.HTTPError, body: str, attempt: int) -> float | None:
    """Seconds to wait before retrying an HTTP error, or None if retrying cannot help."""
    headers = exc.headers
    if exc.code in (403, 429):
        retry_after = headers.get("Retry-After", "")
        if retry_after.isdigit():
            return int(retry_after) + 1
        if headers.get("X-RateLimit-Remaining") == "0":
            return max(int(headers.get("X-RateLimit-Reset", "0")) - time.time(), 0) + 2
        if exc.code == 429 or "rate limit" in body.lower():
            return min(60 * 2 ** (attempt - 1), 180)    # secondary limit: GitHub says wait a minute+
        return None                             # a real "forbidden"
    if exc.code == 408 or exc.code >= 500:
        return 5 * 2 ** (attempt - 1)
    return None


def request(path: str):
    """GET an API path (or full URL) and return (parsed JSON, response headers)."""
    global _give_ups
    url = path if path.startswith("http") else API + path
    headers = {"User-Agent": "profile-cards", "Accept": "application/vnd.github+json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"

    attempt = 0
    while True:
        if _give_ups >= MAX_GIVE_UPS or time.monotonic() - _started > BUDGET_SECONDS:
            raise ApiError(f"{path}: not tried, the GitHub API is unavailable for this run")
        attempt += 1
        status = None
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=40) as reply:
                data = json.load(reply)
                _give_ups = 0
                return data, reply.headers
        except urllib.error.HTTPError as exc:
            status = exc.code
            try:
                body = exc.read()[:300].decode("utf-8", "replace")
            except (OSError, http.client.HTTPException):
                body = ""
            reason = f"HTTP {status}: {body}"
            wait = _retry_wait(exc, body, attempt)
            if wait is None:
                raise ApiError(f"{path}: {reason}", status)
        except (OSError, http.client.HTTPException, ValueError) as exc:
            # no connection, timeout, reset, cut-off or non-JSON reply
            reason, wait = repr(exc), 5 * 2 ** (attempt - 1)

        if attempt >= MAX_ATTEMPTS or wait > BUDGET_SECONDS - (time.monotonic() - _started):
            _give_ups += 1
            raise ApiError(f"{path}: gave up after {attempt} attempts ({reason})", status)
        print(f"retrying {path} in {wait:.0f}s ({reason})", flush=True)
        time.sleep(wait)


def get(path: str):
    return request(path)[0]


def search(path: str):
    """Search API call, paced to the per-minute quota."""
    global _last_search
    pause = SEARCH_PAUSE - (time.monotonic() - _last_search)
    if pause > 0:
        time.sleep(pause)
    try:
        return get(path)
    finally:
        _last_search = time.monotonic()
