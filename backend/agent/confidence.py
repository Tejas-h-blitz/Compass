import os
import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, Iterable, List, Optional, Sequence


@dataclass(frozen=True)
class ConfidenceSignals:
    top1: float
    margin: float
    exact_filename_hit: bool
    result_count: int
    agreement: Optional[float]


def _score(candidate: Dict[str, Any]) -> float:
    try:
        return min(1.0, max(0.0, float(candidate.get("score", 0.0))))
    except (TypeError, ValueError):
        return 0.0


def exact_filename_hit(query: str, candidates: Sequence[Dict[str, Any]]) -> bool:
    normalized = os.path.basename(query.strip()).casefold()
    return bool(
        normalized
        and any(os.path.basename(str(candidate.get("filename", ""))).casefold() == normalized
                for candidate in candidates)
    )


def top_three_agreement(
    keyword_candidates: Sequence[Dict[str, Any]],
    semantic_candidates: Sequence[Dict[str, Any]],
) -> float:
    keyword_paths = {
        str(candidate.get("filepath", candidate.get("id")))
        for candidate in keyword_candidates[:3]
    }
    semantic_paths = {
        str(candidate.get("filepath", candidate.get("id")))
        for candidate in semantic_candidates[:3]
    }
    union = keyword_paths | semantic_paths
    return len(keyword_paths & semantic_paths) / len(union) if union else 0.0


def calculate_confidence(
    candidates: Sequence[Dict[str, Any]],
    query: str,
    keyword_candidates: Optional[Sequence[Dict[str, Any]]] = None,
    semantic_candidates: Optional[Sequence[Dict[str, Any]]] = None,
) -> ConfidenceSignals:
    ranked_scores = sorted((_score(candidate) for candidate in candidates), reverse=True)
    top1 = ranked_scores[0] if ranked_scores else 0.0
    top2 = ranked_scores[1] if len(ranked_scores) > 1 else 0.0
    agreement = None
    if keyword_candidates is not None and semantic_candidates is not None:
        agreement = top_three_agreement(keyword_candidates, semantic_candidates)
    return ConfidenceSignals(
        top1=top1,
        margin=max(0.0, top1 - top2),
        exact_filename_hit=exact_filename_hit(query, candidates),
        result_count=len(candidates),
        agreement=agreement,
    )


def confidence_dict(signals: ConfidenceSignals) -> Dict[str, Any]:
    return asdict(signals)
