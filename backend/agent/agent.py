import json
import logging
import time
from datetime import datetime, tzinfo
from typing import Any, Dict, List, Optional, Sequence, Tuple

from backend.agent.confidence import calculate_confidence, confidence_dict
from backend.agent.config import AgentConfig
from backend.agent.query_parser import DateFilter, estimate_complexity, parse_query
from backend.agent import tools
from backend.models.db import get_db_connection, log_query_decision
from backend.search.generation import get_generations
from backend.search.result_cache import ResultCacheKey, search_result_cache

logger = logging.getLogger(__name__)


def _tool_call(name: str, query: str, filters: Dict[str, Any], limit: int) -> tools.ToolResult:
    if name == "metadata_filter":
        return tools.metadata_filter(filters, limit=limit)
    if name == "keyword_search":
        return tools.keyword_tool(query, filters=filters, limit=limit)
    if name == "semantic_search":
        return tools.semantic_tool(query, filters=filters, limit=limit)
    if name == "hybrid_fuse":
        return tools.hybrid_fuse_tool(query, filters=filters, limit=limit)
    raise ValueError(f"Unknown search tool: {name}")


def _explain(
    candidates: List[Dict[str, Any]],
    query: str,
    interpretations: Sequence[str],
) -> None:
    terms = [term.casefold() for term in query.split() if len(term) > 1]
    for candidate in candidates:
        evidence = dict(candidate.get("evidence", {}))
        why = []
        name = str(candidate.get("filename", "")).casefold()
        matched = [term for term in terms if term in name]
        if matched:
            why.append(f"Filename contains '{matched[0]}'")
        if evidence.get("filters_matched"):
            why.extend(interpretations)
        if evidence.get("sem_score") is not None:
            why.append(f"Semantic similarity {float(evidence['sem_score']):.2f}")
        if evidence.get("kw_rank"):
            why.append(f"Keyword result ranked #{evidence['kw_rank']}")
        if evidence.get("rerank_rank"):
            why.append(f"Reranked #{evidence['rerank_rank']}")
        matched_hints = evidence.get("soft_hints_matched", [])
        if matched_hints:
            why.append("Related to " + ", ".join(matched_hints))
        if not why:
            why.append(f"Matched by {candidate.get('strategy', 'search')}")
        candidate["evidence"] = evidence
        candidate["why"] = why
        candidate.setdefault("explanation", "; ".join(why))


def _personalize(candidates: List[Dict[str, Any]]) -> None:
    from backend.search.personalize import (
        calculate_personalization_boost,
        get_access_history,
    )

    history, max_count = get_access_history()
    for candidate in candidates:
        boost = calculate_personalization_boost(candidate["filepath"], history, max_count)
        base_score = float(candidate.get("score", 0.0))
        candidate["score"] = round(0.85 * base_score + 0.15 * boost["personal_score"], 4)
        candidate["base_score"] = round(base_score, 4)
        evidence = dict(candidate.get("evidence", {}))
        evidence["personalization_boost"] = boost["personal_score"]
        candidate["evidence"] = evidence
        if boost["count"]:
            candidate["why"].append(
                f"Opened {boost['count']} times, last {boost['days_ago']} days ago"
            )
            candidate["explanation"] += f" [Personalized: {boost['count']} opens]"


def _persist_trace(
    query: str,
    plan: Dict[str, Any],
    trace: List[Dict[str, Any]],
    elapsed_ms: float,
    result_count: int,
    reranked: bool,
    relaxed_filters: Sequence[str],
) -> None:
    conn = get_db_connection()
    try:
        conn.execute(
            """INSERT INTO agent_trace
            (query_text, mode, queried_at, plan_json, steps_json, total_ms,
             n_results, reranked, relaxed_filters)
            VALUES (?, 'agent', ?, ?, ?, ?, ?, ?, ?)""",
            (
                query,
                time.time(),
                json.dumps(plan, default=str),
                json.dumps(trace, default=str),
                elapsed_ms,
                result_count,
                int(reranked),
                json.dumps(list(relaxed_filters)),
            ),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        logger.exception("Could not persist agent search trace.")
        raise
    finally:
        conn.close()


def run_agent_search(
    query: str,
    limit: int = 10,
    personalize: bool = True,
    ignore_filters: Sequence[str] = (),
    config: Optional[AgentConfig] = None,
    now: Optional[datetime] = None,
    timezone: Optional[tzinfo] = None,
) -> Dict[str, Any]:
    started = time.perf_counter()
    agent_config = config or AgentConfig.load()
    agent_config.validate()
    parsed = parse_query(
        query,
        now=now or datetime.now(timezone),
        config=agent_config,
        timezone=timezone,
    )
    complexity = estimate_complexity(parsed)
    active_filters = {
        key: value for key, value in parsed.filters.items() if key not in set(ignore_filters)
    }
    plan = {
        "filters": active_filters,
        "interpretations": list(parsed.interpretations),
        "complexity": complexity,
        "warnings": list(parsed.warnings),
        "relaxed_filters": [],
    }
    index_generation, access_generation = get_generations()
    cache_key = ResultCacheKey(
        query,
        "agent",
        personalize,
        tuple(sorted(ignore_filters)),
        index_generation,
        access_generation,
    )
    cached = search_result_cache.get(cache_key)
    if cached is not None:
        full_candidates = cached
        trace = [{
            "tool": "result_cache",
            "reason": "Reused the full ranked candidate list for stable scrolling.",
            "n_results": len(cached),
            "top1": cached[0].get("score", 0.0) if cached else 0.0,
            "margin": None,
            "elapsed_ms": (time.perf_counter() - started) * 1000,
            "decision": "cache hit",
        }]
        strategy = cached[0].get("strategy", "metadata") if cached else "metadata"
        reranked = any(candidate.get("reranked") for candidate in cached)
        confidence = None
    else:
        trace: List[Dict[str, Any]] = []
        relaxed_filters: List[str] = []
        budget_exhausted = False
        residual = parsed.residual_text.strip()
        metadata_only = not residual
        if metadata_only:
            tool_order = ["metadata_filter"]
        elif complexity["level"] == "simple" or complexity["features"]["exact_filename_shape"] or complexity["features"]["has_extension"]:
            tool_order = ["keyword_search", "semantic_search", "hybrid_fuse"]
        elif complexity["level"] == "complex" or complexity["features"]["conceptual_marker"]:
            tool_order = ["semantic_search", "hybrid_fuse"]
        else:
            tool_order = ["keyword_search", "semantic_search", "hybrid_fuse"]

        full_candidates: List[Dict[str, Any]] = []
        keyword_candidates = semantic_candidates = None
        strategy = "metadata"
        confidence = None
        steps = 0

        def execute(name: str, current_filters: Dict[str, Any]) -> Tuple[tools.ToolResult, Any]:
            nonlocal steps, keyword_candidates, semantic_candidates, strategy, confidence
            result = _tool_call(name, residual, current_filters, agent_config.candidate_pool)
            steps += 1
            strategy = {
                "keyword_search": "keyword",
                "semantic_search": "semantic",
                "hybrid_fuse": "hybrid",
                "metadata_filter": "metadata",
            }[name]
            if name == "keyword_search":
                keyword_candidates = result.candidates
                for rank, candidate in enumerate(result.candidates, start=1):
                    evidence = dict(candidate.get("evidence", {}))
                    evidence.update({"kw_score": float(candidate.get("score", 0.0)), "kw_rank": rank})
                    candidate["evidence"] = evidence
            elif name == "semantic_search":
                semantic_candidates = result.candidates
                for rank, candidate in enumerate(result.candidates, start=1):
                    evidence = dict(candidate.get("evidence", {}))
                    evidence.update({"sem_score": float(candidate.get("score", 0.0)), "sem_rank": rank})
                    candidate["evidence"] = evidence
            confidence = calculate_confidence(
                result.candidates,
                query,
                keyword_candidates=keyword_candidates,
                semantic_candidates=semantic_candidates,
            )
            threshold = agent_config.tau_kw if strategy == "keyword" else agent_config.tau_sem
            confident = confidence.exact_filename_hit or (
                confidence.top1 >= threshold and confidence.margin >= agent_config.delta_kw
            )
            if strategy == "hybrid":
                confident = confidence.margin >= agent_config.delta_fused and (
                    (confidence.agreement or 0.0) >= agent_config.agreement_min
                    or confidence.top1 >= agent_config.tau_sem
                )
            trace.append({
                "tool": name,
                "reason": "Metadata-only browse." if name == "metadata_filter" else f"{strategy.title()} retrieval selected from query shape and complexity.",
                "n_results": len(result.candidates),
                "top1": confidence.top1,
                "margin": confidence.margin,
                "elapsed_ms": result.elapsed_ms,
                "decision": "stop" if confident or name == "metadata_filter" else "escalate",
                "notes": result.notes,
                "confidence": confidence_dict(confidence),
            })
            return result, confident

        last_result = None
        for name in tool_order:
            if steps >= agent_config.max_steps:
                break
            elapsed = (time.perf_counter() - started) * 1000
            if not metadata_only and elapsed >= agent_config.latency_budget_ms:
                trace.append({
                    "tool": name,
                    "reason": "The remaining retrieval step would exceed the latency budget.",
                    "n_results": len(full_candidates),
                    "top1": confidence.top1 if confidence else 0.0,
                    "margin": confidence.margin if confidence else 0.0,
                    "elapsed_ms": 0.0,
                    "decision": "skipped: budget exhausted",
                })
                break
            last_result, confident = execute(name, active_filters)
            full_candidates = last_result.candidates
            if not full_candidates and active_filters:
                for key in ("type", "date"):
                    if key in active_filters:
                        active_filters = dict(active_filters)
                        del active_filters[key]
                        relaxed_filters.append(key)
                        plan["relaxed_filters"] = list(relaxed_filters)
                        last_result, confident = execute(name, active_filters)
                        full_candidates = last_result.candidates
                        if full_candidates:
                            break
            if confident or metadata_only or not full_candidates:
                break
            if name == "hybrid_fuse":
                break

        reranked = False
        if (
            full_candidates
            and not metadata_only
            and confidence
            and not (
                confidence.exact_filename_hit
                or confidence.top1 >= agent_config.tau_sem
                and confidence.margin >= agent_config.delta_fused
            )
        ):
            elapsed = (time.perf_counter() - started) * 1000
            if elapsed >= agent_config.latency_budget_ms:
                trace.append({
                    "tool": "rerank",
                    "reason": "Confidence remained low but the latency budget was exhausted.",
                    "n_results": len(full_candidates),
                    "top1": confidence.top1,
                    "margin": confidence.margin,
                    "elapsed_ms": 0.0,
                    "decision": "skipped: budget exhausted",
                })
            elif steps < agent_config.max_steps:
                ranked = tools.rerank(query, full_candidates, agent_config)
                steps += 1
                reranked = not any("reranker unavailable" in note for note in ranked.notes) and any(
                    item.get("reranked") for item in ranked.candidates
                )
                full_candidates = ranked.candidates
                trace.append({
                    "tool": "rerank",
                    "reason": "Low-confidence retrieval; cross-encoder can refine ranking.",
                    "n_results": len(full_candidates),
                    "top1": max((item.get("score", 0.0) for item in full_candidates), default=0.0),
                    "margin": None,
                    "elapsed_ms": ranked.elapsed_ms,
                    "decision": "reranked" if reranked else "skipped",
                    "notes": ranked.notes,
                })

        for candidate in full_candidates:
            candidate.setdefault("strategy", strategy)
            candidate["evidence"] = dict(candidate.get("evidence", {}))
            if active_filters:
                candidate["evidence"]["filters_matched"] = sorted(active_filters)
            content = " ".join(
                (str(candidate.get("filename", "")), str(candidate.get("content_preview", "")))
            ).casefold()
            matched_hints = [hint for hint in parsed.soft_hints if hint.casefold() in content]
            candidate["evidence"]["soft_hints_matched"] = matched_hints
            if matched_hints:
                candidate["score"] = min(
                    1.0,
                    float(candidate.get("score", 0.0)) + 0.03 * len(matched_hints),
                )
        _explain(
            full_candidates,
            residual,
            parsed.interpretations,
        )
        if personalize and full_candidates:
            _personalize(full_candidates)
            full_candidates.sort(key=lambda item: item.get("score", 0.0), reverse=True)
        search_result_cache.set(cache_key, full_candidates)

    elapsed_ms = (time.perf_counter() - started) * 1000
    _persist_trace(
        query, plan, trace, elapsed_ms, len(full_candidates), reranked,
        plan["relaxed_filters"],
    )
    log_query_decision(query, strategy, elapsed_ms, len(full_candidates))
    return {
        "query": query,
        "mode": "agent",
        "strategy": strategy,
        "strategy_chosen": strategy,
        "latency_ms": round(elapsed_ms, 2),
        "results": full_candidates[:limit],
        "reranked": reranked,
        "plan": plan,
        "relaxed_notice": (
            "No files matched the original filters; showing results with "
            + ", ".join(plan["relaxed_filters"])
            + " relaxed."
            if plan["relaxed_filters"]
            else None
        ),
        "trace": trace,
        "confidence": confidence_dict(confidence) if confidence else None,
    }
