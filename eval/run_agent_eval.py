"""Evaluate legacy retrieval and the rule-based agent on the synthetic corpus."""

import argparse
import datetime as dt
import importlib.metadata
import json
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CORPUS_DIR = ROOT / "eval" / "corpus"
MANIFEST_PATH = ROOT / "eval" / "corpus_manifest.json"
QUERIES_PATH = ROOT / "eval" / "agent_queries.json"
AUTHOR_QUERIES_PATH = ROOT / "eval" / "author_queries.json"
REPORTS_DIR = ROOT / "eval" / "reports"
FIXED_NOW = dt.datetime(2026, 10, 24, 12, tzinfo=dt.timezone.utc)
SYSTEMS = (
    "keyword",
    "semantic",
    "hybrid",
    "router",
    "hybrid_rerank",
    "agent_no_rerank",
    "agent",
)


def load_queries(split: str) -> List[Dict[str, Any]]:
    queries = json.loads(QUERIES_PATH.read_text(encoding="utf-8"))
    author = json.loads(AUTHOR_QUERIES_PATH.read_text(encoding="utf-8"))
    for item in author:
        item["source"] = "author"
        queries.append(item)
    if split != "all":
        queries = [item for item in queries if item["split"] == split]
    if not queries:
        raise RuntimeError(f"No queries found for split '{split}'.")
    return queries


def prepare_runtime(data_dir: str = "") -> Tuple[str, bool]:
    if not CORPUS_DIR.is_dir():
        raise FileNotFoundError(
            f"Missing generated corpus at {CORPUS_DIR}; run tools/build_eval_corpus.py first."
        )
    if data_dir:
        target = os.path.abspath(data_dir)
        os.makedirs(target, exist_ok=True)
        temporary = False
    else:
        target = tempfile.mkdtemp(prefix="compass-agent-eval-")
        temporary = True
    os.environ["COMPASS_DATA_DIR"] = target
    from backend.models.db import get_db_connection, init_db
    from backend.scanner.scanner import scan_directory

    init_db()
    corpus_prefix = os.path.abspath(CORPUS_DIR) + os.sep
    connection = get_db_connection()
    try:
        count = connection.execute(
            "SELECT COUNT(*) FROM files WHERE substr(filepath, 1, ?) = ?",
            (len(corpus_prefix), corpus_prefix),
        ).fetchone()[0]
    finally:
        connection.close()
    if count < len(json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))):
        summary = scan_directory(str(CORPUS_DIR), force=False)
        connection = get_db_connection()
        try:
            count = connection.execute(
                "SELECT COUNT(*) FROM files WHERE substr(filepath, 1, ?) = ?",
                (len(corpus_prefix), corpus_prefix),
            ).fetchone()[0]
        finally:
            connection.close()
        if count < 300:
            raise RuntimeError(
                f"Only {count} of 300 evaluation files indexed; scan summary: {summary}"
            )
    return target, temporary


def _call(system: str, query: Dict[str, Any], config=None) -> Dict[str, Any]:
    from backend.agent.agent import run_agent_search
    from backend.agent.config import AgentConfig
    from backend.agent.query_parser import parse_query
    from backend.agent.tools import rerank
    from backend.router.router import route_and_search
    from backend.search.keyword_search import keyword_search
    from backend.search.result_cache import search_result_cache
    from backend.search.semantic_search import semantic_search

    search_result_cache.clear()
    text = query["query"]
    if system == "keyword":
        candidates = keyword_search(text, limit=5)
        return {"results": candidates, "strategy": "keyword", "trace": [], "latency_ms": 0}
    if system == "semantic":
        candidates = semantic_search(text, limit=5)
        return {"results": candidates, "strategy": "semantic", "trace": [], "latency_ms": 0}
    if system in ("hybrid", "router"):
        result = route_and_search(
            text,
            limit=5,
            personalize=False,
            force_strategy="hybrid" if system == "hybrid" else None,
        )
        result["trace"] = []
        return result
    if system == "hybrid_rerank":
        result = route_and_search(
            text, limit=50, personalize=False, force_strategy="hybrid"
        )
        ranked = rerank(text, result["results"], config or AgentConfig.load())
        result["results"] = ranked.candidates[:5]
        result["latency_ms"] += ranked.elapsed_ms
        result["reranked"] = any(item.get("reranked") for item in ranked.candidates)
        result["trace"] = [{"tool": "hybrid_fuse"}, {"tool": "rerank"}]
        return result
    selected_config = config or AgentConfig.load()
    result = run_agent_search(
        text,
        limit=5,
        personalize=False,
        config=selected_config,
        now=FIXED_NOW,
    )
    result["_parsed"] = parse_query(text, FIXED_NOW)
    return result


def _measure_query(
    system: str, query: Dict[str, Any], config=None, repeats: int = 3
) -> Dict[str, Any]:
    final = None
    timings = []
    for _ in range(repeats):
        started = time.perf_counter()
        final = _call(system, query, config)
        timings.append((time.perf_counter() - started) * 1000)
    assert final is not None
    final["_measured_latency_ms"] = statistics.mean(timings)
    final["_repeat_latencies_ms"] = timings
    return final


def _metric_row(result: Dict[str, Any], query: Dict[str, Any]) -> Dict[str, Any]:
    expected = set(query["expected"])
    retrieved = [item.get("filename", "") for item in result.get("results", [])]
    hits = [name for name in retrieved if name in expected]
    p1 = float(bool(retrieved and retrieved[0] in expected))
    hits3 = len(set(retrieved[:3]) & expected)
    p3 = hits3 / 3.0
    recall = hits3 / len(expected) if expected else 0.0
    reciprocal_rank = next(
        (1.0 / (index + 1) for index, name in enumerate(retrieved) if name in expected),
        0.0,
    )
    dcg = sum(1.0 / (index + 1) for index, name in enumerate(retrieved[:5]) if name in expected)
    ideal_hits = min(len(expected), 5)
    idcg = sum(1.0 / (index + 1) for index in range(ideal_hits))
    trace = result.get("trace", [])
    return {
        "p@1": p1,
        "p@3": p3,
        "recall@3": recall,
        "mrr": reciprocal_rank,
        "ndcg@5": dcg / idcg if idcg else 0.0,
        "latency_ms": result.get("_measured_latency_ms", result.get("latency_ms", 0.0)),
        "tool_calls": len(trace) if trace else (
            2 if result.get("strategy_chosen") == "hybrid" else 1
        ),
        "stopped_after_step1": float(len(trace) == 1 and bool(trace)),
        "rerank_invoked": float(any(
            step.get("tool") == "rerank"
            and (
                step.get("decision") == "reranked"
                or (step.get("decision") is None and result.get("reranked") is True)
            )
            for step in trace
        )),
        "retrieved": retrieved,
        "expected": list(expected),
        "category": query["category"],
        "query": query["query"],
        "trace": result.get("trace", []),
    }


def _summarize(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    metric_names = ("p@1", "p@3", "recall@3", "mrr", "ndcg@5", "latency_ms", "tool_calls")
    summary = {
        name: statistics.mean(row[name] for row in rows) if rows else 0.0
        for name in metric_names
    }
    latencies = [row["latency_ms"] for row in rows]
    ordered = sorted(latencies)
    summary["latency_p50_ms"] = ordered[int(0.5 * (len(ordered) - 1))] if ordered else 0.0
    summary["latency_p95_ms"] = ordered[int(0.95 * (len(ordered) - 1))] if ordered else 0.0
    summary["stopped_after_step1_pct"] = (
        100 * statistics.mean(row["stopped_after_step1"] for row in rows) if rows else 0.0
    )
    summary["rerank_invocation_pct"] = (
        100 * statistics.mean(row["rerank_invoked"] for row in rows) if rows else 0.0
    )
    summary["n"] = len(rows)
    return summary


def evaluate(
    queries: Sequence[Dict[str, Any]],
    systems: Sequence[str] = SYSTEMS,
    config=None,
    repeats: int = 3,
) -> Dict[str, Any]:
    detail: Dict[str, List[Dict[str, Any]]] = {system: [] for system in systems}
    raw: Dict[str, List[Dict[str, Any]]] = {system: [] for system in systems}
    if queries and any(
        system in systems
        for system in ("semantic", "hybrid", "router", "hybrid_rerank", "agent_no_rerank", "agent")
    ):
        _call("hybrid_rerank", queries[0], config)
    for query_index, query in enumerate(queries, 1):
        print(f"[{query_index}/{len(queries)}] {query['category']}: {query['query']}", flush=True)
        for system in systems:
            selected_config = config
            if system == "agent_no_rerank":
                from backend.agent.config import AgentConfig

                selected_config = AgentConfig.load()
                selected_config = AgentConfig(**{
                    **selected_config.__dict__,
                    "rerank_enabled": False,
                })
            result = _measure_query(system, query, selected_config, repeats)
            row = _metric_row(result, query)
            detail[system].append(row)
            raw[system].append(result)
    return {
        "metrics": {system: _summarize(rows) for system, rows in detail.items()},
        "per_category": {
            system: {
                category: _summarize([row for row in rows if row["category"] == category])
                for category in sorted({row["category"] for row in rows})
            }
            for system, rows in detail.items()
        },
        "detail": detail,
        "raw": raw,
    }


def _bootstrap(values: Sequence[float], seed: int = 1701) -> Tuple[float, float]:
    rng = random.Random(seed)
    samples = [
        statistics.mean(rng.choices(values, k=len(values)))
        for _ in range(1000)
    ]
    samples.sort()
    return samples[24], samples[974]


def _paired_bootstrap(
    left: Sequence[float], right: Sequence[float], seed: int
) -> Dict[str, float]:
    differences = [a - b for a, b in zip(left, right)]
    low, high = _bootstrap(differences, seed)
    rng = random.Random(seed + 1)
    samples = [
        statistics.mean(rng.choices(differences, k=len(differences)))
        for _ in range(1000)
    ]
    p_value = min(1.0, 2 * min(sum(value <= 0 for value in samples), sum(value >= 0 for value in samples)) / len(samples))
    return {"mean_difference": statistics.mean(differences), "ci95_low": low, "ci95_high": high, "p_value": p_value}


def _filter_metrics(queries: Sequence[Dict[str, Any]]) -> Dict[str, float]:
    from backend.agent.query_parser import parse_query

    true_positive = false_positive = false_negative = 0
    for query in queries:
        expected = query.get("expected_filters", {})
        parsed = parse_query(query["query"], FIXED_NOW)
        predicted = set()
        if parsed.filters.get("type"):
            predicted.add("type")
            if "type" not in expected or parsed.filters["type"][0] != expected.get("type"):
                false_positive += 1
            else:
                true_positive += 1
        if "date" in parsed.filters:
            predicted.add("date")
            if "max_days" not in expected:
                false_positive += 1
            else:
                true_positive += 1
        if "unsupported_type" in expected and any("not an indexed" in warning for warning in parsed.warnings):
            predicted.add("unsupported_type")
            true_positive += 1
        for field in ("type", "date", "unsupported_type"):
            present = ("type" in expected) if field == "type" else (
                "max_days" in expected if field == "date" else "unsupported_type" in expected
            )
            if present and field not in predicted:
                false_negative += 1
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    return {"precision": precision, "recall": recall}


def _complexity_analysis(
    queries: Sequence[Dict[str, Any]], raw: Dict[str, List[Dict[str, Any]]]
) -> Dict[str, Any]:
    from backend.agent.query_parser import estimate_complexity, parse_query

    labels = ("keyword", "semantic", "hybrid", "none")
    matrix = {entry: {actual: 0 for actual in labels} for entry in labels}
    oracle_matches = total = 0
    for index, query in enumerate(queries):
        parsed = parse_query(query["query"], FIXED_NOW)
        complexity = estimate_complexity(parsed)["level"]
        entry = "semantic" if complexity == "complex" else "keyword"
        available = []
        for system in ("keyword", "semantic", "hybrid"):
            if system in raw:
                result = raw[system][index]
                metric = _metric_row(result, query)
                if metric["p@1"]:
                    available.append((float(result.get("_measured_latency_ms", 0.0)), system))
        oracle = min(available)[1] if available else "none"
        matrix[entry][oracle] += 1
        total += 1
        oracle_matches += entry == oracle
    return {"entry_vs_cheapest_oracle": matrix, "agreement": oracle_matches / total if total else 0.0}


def machine_info() -> Dict[str, Any]:
    import ctypes

    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    ram_gb = None
    if os.name == "nt":
        memory = MemoryStatus()
        memory.dwLength = ctypes.sizeof(MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            ram_gb = round(memory.ullTotalPhys / (1024 ** 3), 2)
    packages = {}
    for name in ("sentence-transformers", "chromadb", "fastapi", "numpy", "torch"):
        try:
            packages[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            packages[name] = "not installed"
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip()
    dirty = bool(subprocess.run(
        ["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.strip())
    return {
        "cpu": platform.processor() or platform.machine(),
        "ram_gb": ram_gb,
        "python": platform.python_version(),
        "packages": packages,
        "git_commit": commit,
        "git_worktree_dirty": dirty,
    }


def _report_markdown(report: Dict[str, Any]) -> str:
    lines = [
        f"# Agent evaluation — {report['split']}",
        "",
        f"- Git HEAD: `{report['machine']['git_commit']}` (worktree dirty: {report['machine']['git_worktree_dirty']})",
        f"- CPU: {report['machine']['cpu']}; RAM: {report['machine']['ram_gb']} GB",
        f"- Python: {report['machine']['python']}; packages: `{json.dumps(report['machine']['packages'], sort_keys=True)}`",
        f"- Queries: {report['query_count']}; corpus files: {report['corpus_files']}; measured warm runs/query/system: {report['repeats']}; run date: {report['run_date']}",
        "- Corpus is synthetic and AI-assisted. The test split is held out and must not be used for threshold tuning.",
        "",
        "## Overall metrics",
        "",
        "| System | P@1 | P@3 | Recall@3 | MRR | nDCG@5 | Mean ms | P50 ms | P95 ms | Tool calls | Step-1 stop % | Rerank % |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for system, metrics in report["results"]["metrics"].items():
        lines.append(
            f"| {system} | {metrics['p@1']:.3f} | {metrics['p@3']:.3f} | {metrics['recall@3']:.3f} | {metrics['mrr']:.3f} | {metrics['ndcg@5']:.3f} | {metrics['latency_ms']:.1f} | {metrics['latency_p50_ms']:.1f} | {metrics['latency_p95_ms']:.1f} | {metrics['tool_calls']:.2f} | {metrics['stopped_after_step1_pct']:.1f} | {metrics['rerank_invocation_pct']:.1f} |"
        )
    lines.extend(["", "## Per-category metrics", ""])
    for system, categories in report["results"]["per_category"].items():
        lines.extend([f"### {system}", "", "| Category | N | P@1 | MRR | nDCG@5 | Mean ms |", "|---|---:|---:|---:|---:|---:|"])
        for category, metrics in categories.items():
            lines.append(f"| {category} | {metrics['n']} | {metrics['p@1']:.3f} | {metrics['mrr']:.3f} | {metrics['ndcg@5']:.3f} | {metrics['latency_ms']:.1f} |")
        lines.append("")
    lines.extend([
        "## Confidence intervals and paired comparisons",
        "",
        "| System | P@1 95% CI | MRR 95% CI |",
        "|---|---:|---:|",
    ])
    for system, interval in report["confidence_intervals"].items():
        lines.append(f"| {system} | [{interval['p@1'][0]:.3f}, {interval['p@1'][1]:.3f}] | [{interval['mrr'][0]:.3f}, {interval['mrr'][1]:.3f}] |")
    lines.extend(["", json.dumps(report["paired_bootstrap"], indent=2), "", "## Parser and complexity diagnostics", "",
                  f"- Parser filter precision: {report['parser_filters']['precision']:.3f}; recall: {report['parser_filters']['recall']:.3f}.",
                  f"- Complexity estimator agreement with cheapest successful strategy: {report['complexity']['agreement']:.3f}.",
                  f"- Entry-vs-oracle confusion table: `{json.dumps(report['complexity']['entry_vs_cheapest_oracle'], sort_keys=True)}`.",
                  "- The complexity estimate is a hand-written heuristic; low oracle agreement means it is not a reliable strategy selector.",
                  ""])
    return "\n".join(lines)


def _claim_test_split() -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    marker = REPORTS_DIR / ".test_split_started"
    try:
        with marker.open("x", encoding="utf-8") as handle:
            handle.write(dt.datetime.now(dt.timezone.utc).isoformat())
    except FileExistsError as exc:
        raise RuntimeError(
            "Held-out test evaluation was already started; refusing a second run."
        ) from exc


def run(split: str, data_dir: str = "", repeats: int = 1) -> Dict[str, Any]:
    if repeats < 1:
        raise ValueError("Evaluation repeats must be at least one.")
    queries = load_queries(split)
    runtime_dir, temporary = prepare_runtime(data_dir)
    if split in ("test", "all"):
        try:
            _claim_test_split()
        except RuntimeError:
            if temporary:
                chroma = sys.modules.get("backend.search.semantic_search")
                if chroma is not None:
                    chroma._collection = None
                    chroma._chroma_client = None
                    chroma._active_chroma_dir = None
                shutil.rmtree(runtime_dir)
            raise
    results = evaluate(queries, repeats=repeats)
    filter_metrics = _filter_metrics(queries)
    confidence = {}
    for system, rows in results["detail"].items():
        confidence[system] = {
            "p@1": _bootstrap([row["p@1"] for row in rows]),
            "mrr": _bootstrap([row["mrr"] for row in rows], seed=1702),
        }
    paired = {
        "agent_vs_router_p@1": _paired_bootstrap(
            [row["p@1"] for row in results["detail"]["agent"]],
            [row["p@1"] for row in results["detail"]["router"]],
            1710,
        ),
        "agent_vs_router_mrr": _paired_bootstrap(
            [row["mrr"] for row in results["detail"]["agent"]],
            [row["mrr"] for row in results["detail"]["router"]],
            1711,
        ),
        "agent_vs_hybrid_rerank_p@1": _paired_bootstrap(
            [row["p@1"] for row in results["detail"]["agent"]],
            [row["p@1"] for row in results["detail"]["hybrid_rerank"]],
            1712,
        ),
        "agent_vs_hybrid_rerank_mrr": _paired_bootstrap(
            [row["mrr"] for row in results["detail"]["agent"]],
            [row["mrr"] for row in results["detail"]["hybrid_rerank"]],
            1713,
        ),
    }
    comparison_systems = {key: results["raw"][key] for key in ("keyword", "semantic", "hybrid")}
    comparison_systems["router"] = results["raw"]["router"]
    report = {
        "split": split,
        "run_date": dt.datetime.now(dt.timezone.utc).isoformat(),
        "machine": machine_info(),
        "query_count": len(queries),
        "corpus_files": len(json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))),
        "repeats": repeats,
        "parser_filters": filter_metrics,
        "complexity": _complexity_analysis(queries, comparison_systems),
        "confidence_intervals": confidence,
        "paired_bootstrap": paired,
        "results": {
            "metrics": results["metrics"],
            "per_category": results["per_category"],
            "detail": results["detail"],
        },
    }
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORTS_DIR / f"agent_eval_{split}_{report['machine']['git_commit'][:12]}.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    report_path.with_suffix(".md").write_text(_report_markdown(report), encoding="utf-8")
    if split in ("test", "all"):
        (REPORTS_DIR / f"agent_eval_test_{report['machine']['git_commit'][:12]}.json").write_text(
            json.dumps(report, indent=2), encoding="utf-8"
        )
        (REPORTS_DIR / f"agent_eval_test_{report['machine']['git_commit'][:12]}.md").write_text(
            _report_markdown(report), encoding="utf-8"
        )
        _write_failures(report)
    print(_report_markdown(report))
    if temporary:
        chroma = sys.modules.get("backend.search.semantic_search")
        if chroma is not None:
            chroma._collection = None
            chroma._chroma_client = None
            chroma._active_chroma_dir = None
        shutil.rmtree(runtime_dir)
    return report


def _write_failures(report: Dict[str, Any]) -> None:
    detail = report["results"]["detail"]
    lines = ["# Agent evaluation failures", "", "Worst test-split failures by category.", ""]
    for category in sorted({row["category"] for row in detail["agent"]}):
        failures = [
            (index, row)
            for index, row in enumerate(detail["agent"])
            if row["category"] == category and row["mrr"] < 1.0
        ]
        failures.sort(key=lambda item: (item[1]["mrr"], item[1]["p@1"], item[1]["query"]))
        lines.extend([f"## {category}", ""])
        if not failures:
            lines.extend(["No failures in this category.", ""])
            continue
        for index, row in failures[:5]:
            trace = detail["agent"][index].get("trace", [])
            lines.extend([
                f"- Query: `{row['query']}`",
                f"  - Expected: {', '.join(row['expected']) or '(no result)'}. Retrieved: {', '.join(row['retrieved']) or '(none)'}.",
                f"  - Likely cause: retrieval ranking or query/filter interpretation failed on this held-out case.",
                f"  - Trace: `{json.dumps(trace, ensure_ascii=True)}`",
            ])
        lines.append("")
    (REPORTS_DIR / "agent_failures.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("dev", "test", "all"), default="dev")
    parser.add_argument("--data-dir", default="", help="Optional isolated data directory; defaults to a new temporary directory.")
    parser.add_argument("--repeats", type=int, default=1, help="Measured warm runs per query/system (default: 1).")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be at least one.")
    run(args.split, args.data_dir, args.repeats)


if __name__ == "__main__":
    main()
