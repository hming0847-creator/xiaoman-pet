# -*- coding: utf-8 -*-
"""滑动窗口限流 — 内存实现，单进程有效"""

import threading
import time
from collections import defaultdict


class RateLimiter:
    """线程安全的滑动窗口限流器"""

    def __init__(self, max_requests: int, window_seconds: float):
        self._max = max_requests
        self._window = window_seconds
        self._buckets: dict[str, list[float]] = defaultdict(list)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.time()
        cutoff = now - self._window
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] < cutoff:
                bucket.pop(0)
            if len(bucket) >= self._max:
                return False
            bucket.append(now)
            return True
