"""Back off when a site answers 429 Too Many Requests.

Two parts:
  * retry_delay(): how long to wait before retrying one throttled request -
    the server's Retry-After header if it sent one, otherwise exponential
    back-off (2, 4, 8, 16, 32 s with a little jitter).
  * Throttle: a crawl-wide brake for the site being crawled. Each 429 doubles
    the minimum gap between requests (1 s up to MAX_GAP); a run of successful
    responses eases it off again, so the crawl settles at a pace the site
    accepts instead of every worker hammering it and getting 429s.
"""
import random
import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

RATE_LIMITED = 429
MAX_RETRY_WAIT = 60.0   # never sleep longer than this for one retry
MAX_GAP = 5.0           # slowest pace the brake will impose, seconds/request
EASE_AFTER = 10         # successful responses before the brake is halved


def parse_retry_after(value, now=None):
    """Seconds to wait from a Retry-After header (seconds or HTTP date), or None."""
    if not value:
        return None
    value = value.strip()
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = parsedate_to_datetime(value)
    except (TypeError, ValueError, IndexError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    now = now or datetime.now(timezone.utc)
    return max(0.0, (when - now).total_seconds())


def retry_delay(attempt, retry_after=None):
    """Seconds to wait before retry number `attempt` (0-based)."""
    server = parse_retry_after(retry_after)
    if server is not None:
        return min(server, MAX_RETRY_WAIT)
    return min(2.0 * (2 ** attempt) * random.uniform(0.8, 1.2), MAX_RETRY_WAIT)


class Throttle:
    """Crawl-wide minimum gap between requests to the crawled site, raised by 429s."""

    def __init__(self):
        self.gap = 0.0
        self._ok_streak = 0
        self._last = 0.0
        self._lock = threading.Lock()
        self.events = 0  # 429s seen, for logging

    def wait(self):
        """Block until the current gap since the last request has passed."""
        with self._lock:
            if self.gap <= 0:
                return
            now = time.monotonic()
            sleep_for = self._last + self.gap - now
            if sleep_for > 0:
                time.sleep(sleep_for)
            self._last = time.monotonic()

    def throttled(self):
        with self._lock:
            self.events += 1
            self._ok_streak = 0
            self.gap = min(MAX_GAP, max(1.0, self.gap * 2))
            return self.gap

    def ok(self):
        with self._lock:
            if self.gap <= 0:
                return
            self._ok_streak += 1
            if self._ok_streak >= EASE_AFTER:
                self._ok_streak = 0
                self.gap = self.gap / 2 if self.gap > 0.5 else 0.0
