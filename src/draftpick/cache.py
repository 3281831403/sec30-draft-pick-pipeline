"""Bounded store for assembled hit lists.

The store keeps at most ``capacity`` residents using deterministic FIFO
eviction (insertion order is the residency order).  Determinism matters here:
the same request sequence must produce the same cache accounting and, because
recomputation is itself deterministic, the same answers on every run.

Values stored are the pipeline's private canonical lists; callers only ever
receive defensive copies, so mutating a returned list or row cannot poison a
later replay.  Capacity zero disables retention entirely.
"""

from __future__ import annotations


class Cache:
    """A small key/value store with a bounded resident count."""

    def __init__(self, capacity=8):
        self.capacity = int(capacity)
        self._data = {}
        self.hits = 0
        self.misses = 0

    def get(self, key):
        if key in self._data:
            self.hits += 1
            return self._data[key]
        self.misses += 1
        return None

    def put(self, key, value):
        if self.capacity <= 0:
            return
        if key in self._data:
            self._data[key] = value
            return
        if len(self._data) >= self.capacity:
            oldest = next(iter(self._data))
            del self._data[oldest]
        self._data[key] = value

    def stats(self):
        return {
            "hits": self.hits,
            "misses": self.misses,
            "size": len(self._data),
        }

    def keys(self):
        return sorted(self._data.keys())
