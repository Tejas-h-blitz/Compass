import logging
import math
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, time as datetime_time, timedelta, tzinfo
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from backend.agent.config import AgentConfig
from backend.agent.query_parser import DateFilter
from backend.models.db import get_db_connection
from backend.search.keyword_search import keyword_search as legacy_keyword_search
from backend.search.semantic_search import semantic_search as legacy_semantic_search

logger = logging.getLogger(__name__)
_RERANKER_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"
_reranker = None
_reranker_lock = threading.Lock()
_SUPPORTED_TYPE_FILTERS = {
    ".txt", ".md", ".pdf", ".docx", ".py", ".js", ".ts", ".html", ".css",
    ".java", ".c", ".cpp", ".h", ".json", ".yaml", ".yml", ".csv",
}


@dataclass
class ToolResult:
    candidates: List[Dict[str, Any]]
    elapsed_ms: float
    notes: List[str] = field(default_factory=list)


def _load_cross_encoder():
    from sentence_transformers import CrossEncoder

    return CrossEncoder(_RERANKER_NAME, max_length=256)


def _as_epoch(value: datetime, timezone: Optional[tzinfo]) -> float:
    if value.tzinfo is None and timezone is not None:
        value = value.replace(tzinfo=timezone)
    return value.timestamp()


def _date_bounds(
    value: DateFilter,
    timezone: Optional[tzinfo],
) -> Tuple[Optional[float], Optional[float]]:
    start = None
    end = None
    if value.start is not None:
        start = _as_epoch(datetime.combine(value.start, datetime_time.min), timezone)
    if value.end is not None:
        exclusive_end = value.end + timedelta(days=1)
        end = _as_epoch(datetime.combine(exclusive_end, datetime_time.min), timezone)
    return start, end


def _validated_filters(filters: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    filters = filters or {}
    unknown = set(filters) - {"type", "date"}
    if unknown:
        raise ValueError(f"Unsupported search filter(s): {', '.join(sorted(unknown))}")

    validated: Dict[str, Any] = {}
    if "type" in filters:
        values = filters["type"]
        if not isinstance(values, (list, tuple)) or not values:
            raise ValueError("The type filter must be a non-empty list.")
        if any(
            not isinstance(value, str) or value.lower() not in _SUPPORTED_TYPE_FILTERS
            for value in values
        ):
            raise ValueError("Type filters must be supported file extensions.")
        validated["type"] = tuple(dict.fromkeys(values))
    if "date" in filters:
        date_filter = filters["date"]
        if not isinstance(date_filter, DateFilter):
            raise ValueError("The date filter must be a parsed DateFilter.")
        if date_filter.field not in ("modified_at", "last_accessed"):
            raise ValueError("Unsupported date filter field.")
        if date_filter.start is None and date_filter.end is None:
            raise ValueError("The date filter must include a start or end boundary.")
        validated["date"] = date_filter
    return validated


def metadata_filter(
    filters: Optional[Dict[str, Any]] = None,
    limit: Optional[int] = 50,
    timezone: Optional[tzinfo] = None,
) -> ToolResult:
    started = time.perf_counter()
    if limit is not None and limit < 1:
        raise ValueError("limit must be at least 1.")
    validated = _validated_filters(filters)
    clauses: List[str] = []
    params: List[Any] = []
    join_access = False

    if "type" in validated:
        file_types = validated["type"]
        clauses.append(f"f.file_type IN ({','.join('?' for _ in file_types)})")
        params.extend(file_types)

    if "date" in validated:
        date_filter = validated["date"]
        if date_filter.field == "last_accessed":
            join_access = True
            date_column = "a.last_accessed"
        else:
            date_column = "f.modified_at"
        start_epoch, end_epoch = _date_bounds(date_filter, timezone)
        if start_epoch is not None:
            clauses.append(f"{date_column} >= ?")
            params.append(start_epoch)
        if end_epoch is not None:
            clauses.append(f"{date_column} < ?")
            params.append(end_epoch)

    access_join = (
        "JOIN (SELECT filepath, MAX(accessed_at) AS last_accessed "
        "FROM access_log GROUP BY filepath) a ON a.filepath = f.filepath"
        if join_access
        else ""
    )
    where_clause = " WHERE " + " AND ".join(clauses) if clauses else ""
    sort_column = "a.last_accessed" if join_access else "f.modified_at"
    limit_clause = "LIMIT ?" if limit is not None else ""
    sql = f"""
        SELECT f.id, f.filepath, f.filename, f.file_type, f.file_size,
               f.created_at, f.modified_at
               {', a.last_accessed' if join_access else ''}
        FROM files f
        {access_join}
        {where_clause}
        ORDER BY {sort_column} DESC, f.id ASC
        {limit_clause}
    """
    if limit is not None:
        params.append(limit)
    conn = get_db_connection()
    try:
        rows = conn.execute(sql, params).fetchall()
    finally:
        conn.close()

    candidates = []
    for row in rows:
        candidate = {
            "id": row[0],
            "filepath": row[1],
            "filename": row[2],
            "file_type": row[3],
            "file_size": row[4],
            "created_at": row[5],
            "modified_at": row[6],
            "score": 0.0,
            "strategy": "metadata",
            "evidence": {"filters_matched": sorted(validated)},
        }
        if join_access:
            candidate["last_accessed"] = row[7]
        candidates.append(candidate)

    return ToolResult(
        candidates=candidates,
        elapsed_ms=(time.perf_counter() - started) * 1000,
    )


def _allowed_paths(
    filters: Optional[Dict[str, Any]],
    limit: int,
    timezone: Optional[tzinfo],
) -> Tuple[Optional[List[str]], List[str]]:
    validated = _validated_filters(filters)
    if not validated:
        return None, []
    result = metadata_filter(validated, limit=None, timezone=timezone)
    return [candidate["filepath"] for candidate in result.candidates], []


def keyword_tool(
    query: str,
    filters: Optional[Dict[str, Any]] = None,
    limit: int = 50,
    timezone: Optional[tzinfo] = None,
) -> ToolResult:
    started = time.perf_counter()
    paths, notes = _allowed_paths(filters, limit, timezone)
    candidates = legacy_keyword_search(
        query,
        limit=limit,
        allowed_filepaths=paths,
    )
    allowed = set(paths) if paths is not None else None
    candidates = [
        candidate for candidate in candidates
        if allowed is None or candidate["filepath"] in allowed
    ]
    return ToolResult(candidates, (time.perf_counter() - started) * 1000, notes)


def semantic_tool(
    query: str,
    filters: Optional[Dict[str, Any]] = None,
    limit: int = 50,
    timezone: Optional[tzinfo] = None,
) -> ToolResult:
    started = time.perf_counter()
    paths, notes = _allowed_paths(filters, limit, timezone)
    candidates = legacy_semantic_search(
        query,
        limit=limit,
        allowed_filepaths=paths,
    )
    allowed = set(paths) if paths is not None else None
    candidates = [
        candidate for candidate in candidates
        if allowed is None or candidate["filepath"] in allowed
    ]
    return ToolResult(candidates, (time.perf_counter() - started) * 1000, notes)


def hybrid_fuse_tool(
    query: str,
    filters: Optional[Dict[str, Any]] = None,
    limit: int = 50,
    timezone: Optional[tzinfo] = None,
    hybrid_weight: float = 0.5,
) -> ToolResult:
    started = time.perf_counter()
    keyword_result = keyword_tool(query, filters, limit, timezone)
    semantic_result = semantic_tool(query, filters, limit, timezone)
    by_path: Dict[str, Dict[str, Any]] = {}

    for candidate in keyword_result.candidates:
        merged = dict(candidate)
        merged["evidence"] = {
            "kw_score": float(candidate["score"]),
            "kw_rank": len(by_path) + 1,
        }
        by_path[candidate["filepath"]] = merged

    for rank, candidate in enumerate(semantic_result.candidates, start=1):
        filepath = candidate["filepath"]
        if filepath in by_path:
            merged = by_path[filepath]
            merged["evidence"]["sem_score"] = float(candidate["score"])
            merged["evidence"]["sem_rank"] = rank
            merged["content_preview"] = candidate.get("content_preview", "")
        else:
            merged = dict(candidate)
            merged["evidence"] = {
                "kw_score": 0.0,
                "kw_rank": None,
                "sem_score": float(candidate["score"]),
                "sem_rank": rank,
            }
            by_path[filepath] = merged

    for candidate in by_path.values():
        evidence = candidate["evidence"]
        kw_score = evidence.get("kw_score", 0.0)
        sem_score = evidence.get("sem_score", 0.0)
        candidate["score"] = round(
            hybrid_weight * kw_score + (1.0 - hybrid_weight) * sem_score,
            4,
        )
        candidate["strategy"] = "hybrid"

    results = sorted(
        by_path.values(),
        key=lambda candidate: (-candidate["score"], candidate["filepath"]),
    )[:limit]
    return ToolResult(
        results,
        (time.perf_counter() - started) * 1000,
        keyword_result.notes + semantic_result.notes,
    )


def rerank(
    query: str,
    candidates: Sequence[Dict[str, Any]],
    config: Optional[AgentConfig] = None,
    model_loader: Optional[Callable[[], Any]] = None,
) -> ToolResult:
    started = time.perf_counter()
    agent_config = config if config is not None else AgentConfig.load()
    agent_config.validate()
    unchanged = [dict(candidate) for candidate in candidates]
    if not agent_config.rerank_enabled:
        return ToolResult(unchanged, (time.perf_counter() - started) * 1000, ["reranker disabled"])
    if not unchanged:
        return ToolResult(unchanged, (time.perf_counter() - started) * 1000)

    global _reranker
    try:
        if _reranker is None:
            with _reranker_lock:
                if _reranker is None:
                    _reranker = (model_loader or _load_cross_encoder)()
        top_k = min(agent_config.rerank_top_k, 30, len(unchanged))
        top_candidates = unchanged[:top_k]
        pairs = [
            (
                query,
                f"{candidate.get('filename', '')}\n{candidate.get('content_preview', '')}",
            )
            for candidate in top_candidates
        ]
        logits = _reranker.predict(pairs, batch_size=16, show_progress_bar=False)
        reranked = []
        for rank, (candidate, raw_logit) in enumerate(
            sorted(zip(top_candidates, logits), key=lambda item: float(item[1]), reverse=True),
            start=1,
        ):
            score = _sigmoid(float(raw_logit))
            candidate["score"] = score
            evidence = dict(candidate.get("evidence", {}))
            evidence["rerank_score"] = score
            evidence["rerank_rank"] = rank
            candidate["evidence"] = evidence
            candidate["reranked"] = True
            reranked.append(candidate)
        for candidate in unchanged[top_k:]:
            candidate["reranked"] = False
        return ToolResult(
            reranked + unchanged[top_k:],
            (time.perf_counter() - started) * 1000,
        )
    except Exception as error:
        logger.warning("Cross-encoder reranking skipped: %s", error)
        return ToolResult(
            unchanged,
            (time.perf_counter() - started) * 1000,
            [f"reranker unavailable: {type(error).__name__}"],
        )


def _sigmoid(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exp_value = math.exp(value)
    return exp_value / (1.0 + exp_value)


TOOL_REGISTRY: Dict[str, Callable[..., ToolResult]] = {
    "metadata_filter": metadata_filter,
    "keyword_search": keyword_tool,
    "semantic_search": semantic_tool,
    "hybrid_fuse": hybrid_fuse_tool,
    "rerank": rerank,
}
