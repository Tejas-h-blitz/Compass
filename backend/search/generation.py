import threading
from typing import Tuple

_lock = threading.Lock()
_index_generation = 0
_access_generation = 0


def bump_index_generation() -> int:
    global _index_generation
    with _lock:
        _index_generation += 1
        return _index_generation


def bump_access_generation() -> int:
    global _access_generation
    with _lock:
        _access_generation += 1
        return _access_generation


def get_generations() -> Tuple[int, int]:
    with _lock:
        return _index_generation, _access_generation
