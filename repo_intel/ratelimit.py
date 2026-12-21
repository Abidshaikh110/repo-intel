"""A small thread-safe sliding-window rate limiter."""

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable


class SlidingWindowLimiter:
    """Allow at most *limit* events per *window* seconds. ``limit <= 0`` = unlimited."""

    def __init__(
        self,
        limit: int,
        window: float = 3600.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.limit = limit
        self.window = window
        self._clock = clock
        self._events: deque[float] = deque()
        self._lock = threading.Lock()

    def _evict(self, now: float) -> None:
        while self._events and now - self._events[0] >= self.window:
            self._events.popleft()

    def allow(self) -> bool:
        """Record an event and return True if it is within the limit."""
        if self.limit <= 0:
            return True
        with self._lock:
            now = self._clock()
            self._evict(now)
            if len(self._events) >= self.limit:
                return False
            self._events.append(now)
            return True

    def retry_after(self) -> float:
        """Seconds until the next event would be allowed (0 if allowed now)."""
        if self.limit <= 0:
            return 0.0
        with self._lock:
            now = self._clock()
            self._evict(now)
            if len(self._events) < self.limit:
                return 0.0
            return max(0.0, self.window - (now - self._events[0]))
