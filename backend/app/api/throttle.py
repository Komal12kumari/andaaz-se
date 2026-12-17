"""In-memory request throttling."""

import threading
import time
from collections import deque

from app.core.errors import TooManyRequests


class Throttle:
    """A sliding window per key, in memory. Cognito has its own limits; this stops us relaying a flood to it."""

    def __init__(self, limit: int, window_seconds: float, max_keys: int = 10_000):
        self.limit = limit
        self.window = window_seconds
        self.max_keys = max_keys
        self.hits: dict[str, deque[float]] = {}
        self.lock = threading.Lock()

    def check(self, key: str) -> None:
        now = time.monotonic()
        with self.lock:
            if len(self.hits) >= self.max_keys:
                self.hits = {k: q for k, q in self.hits.items() if q and q[-1] > now - self.window}
            queue = self.hits.setdefault(key, deque())
            while queue and queue[0] <= now - self.window:
                queue.popleft()
            if len(queue) >= self.limit:
                raise TooManyRequests("Too many attempts. Wait a few minutes and try again.")
            queue.append(now)
