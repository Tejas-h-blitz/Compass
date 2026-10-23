import copy
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple


@dataclass(frozen=True)
class ResultCacheKey:
    query: str
    mode: str
    personalize: bool
    ignore_filters: Tuple[str, ...]
    index_generation: int
    access_generation: int


class SearchResultCache:
    def __init__(self, ttl_seconds: float = 60.0, clock: Callable[[], float] = time.monotonic):
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive.")
        self._ttl_seconds = ttl_seconds
        self._clock = clock
        self._lock = threading.RLock()
        self._entries: Dict[ResultCacheKey, Tuple[float, List[Dict[str, Any]]]] = {}

    def get(self, key: ResultCacheKey) -> Optional[List[Dict[str, Any]]]:
        now = self._clock()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            expires_at, candidates = entry
            if expires_at <= now:
                del self._entries[key]
                return None
            return copy.deepcopy(candidates)

    def set(self, key: ResultCacheKey, candidates: List[Dict[str, Any]]) -> None:
        now = self._clock()
        with self._lock:
            self._entries[key] = (now + self._ttl_seconds, copy.deepcopy(candidates))
            self._remove_expired(now)

    def get_page(self, key: ResultCacheKey, limit: int) -> Optional[List[Dict[str, Any]]]:
        if limit < 0:
            raise ValueError("limit must not be negative.")
        candidates = self.get(key)
        return None if candidates is None else candidates[:limit]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def _remove_expired(self, now: float) -> None:
        expired = [key for key, (expires_at, _) in self._entries.items() if expires_at <= now]
        for key in expired:
            del self._entries[key]


search_result_cache = SearchResultCache()
