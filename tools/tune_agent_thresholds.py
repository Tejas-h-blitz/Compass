"""Tune the deterministic agent thresholds using only the development split."""

import argparse
import datetime as dt
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.agent.config import AgentConfig
from eval.run_agent_eval import (
    FIXED_NOW,
    REPORTS_DIR,
    _call,
    _metric_row,
    load_queries,
    machine_info,
    prepare_runtime,
)


GRID = (
    {"tau_kw": 0.65, "delta_kw": 0.10, "tau_sem": 0.60, "delta_fused": 0.08},
    {"tau_kw": 0.80, "delta_kw": 0.20, "tau_sem": 0.70, "delta_fused": 0.12},
    {"tau_kw": 0.90, "delta_kw": 0.25, "tau_sem": 0.80, "delta_fused": 0.16},
    {"tau_kw": 0.70, "delta_kw": 0.15, "tau_sem": 0.75, "delta_fused": 0.10},
)


def tune(split: str, data_dir: str = "") -> dict:
    if split != "dev":
        raise ValueError("Threshold tuning is restricted to --split dev; test data is held out.")
    queries = load_queries("dev")
    prepare_runtime(data_dir)
    baseline = AgentConfig.load()
    outcomes = []
    for index, candidate in enumerate(GRID, start=1):
        config = AgentConfig(**{**baseline.__dict__, **candidate})
        rows = []
        latencies = []
        for query_index, query in enumerate(queries, start=1):
            if query_index == 1:
                _call("agent", query, config)
            result = _call("agent", query, config)
            row = _metric_row(result, query)
            rows.append(row)
            latencies.append(float(result.get("latency_ms", 0.0)))
        p1 = statistics.mean(row["p@1"] for row in rows)
        mrr = statistics.mean(row["mrr"] for row in rows)
        mean_latency = statistics.mean(latencies)
        outcomes.append({
            "grid_index": index,
            "thresholds": candidate,
            "p@1": p1,
            "mrr": mrr,
            "mean_latency_ms": mean_latency,
            "within_latency_budget": mean_latency <= baseline.latency_budget_ms,
        })
        print(
            f"grid {index}/{len(GRID)} P@1={p1:.3f} MRR={mrr:.3f} "
            f"mean={mean_latency:.1f}ms",
            flush=True,
        )
    viable = [item for item in outcomes if item["within_latency_budget"]]
    if not viable:
        raise RuntimeError("No threshold configuration met the configured latency budget.")
    selected = max(viable, key=lambda item: (item["p@1"], item["mrr"], -item["mean_latency_ms"]))
    chosen = AgentConfig(**{**baseline.__dict__, **selected["thresholds"]})
    config_path = ROOT / "backend" / "agent" / "config.json"
    config_path.write_text(json.dumps(chosen.__dict__, indent=2) + "\n", encoding="utf-8")

    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    head = machine_info()["git_commit"][:12]
    report = {
        "split": "dev",
        "run_date": dt.datetime.now(dt.timezone.utc).isoformat(),
        "git_head": head,
        "query_count": len(queries),
        "selected": selected,
        "grid": outcomes,
        "test_split_used": False,
    }
    report_path = REPORTS_DIR / f"threshold_tuning_dev_{head}.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    markdown = [
        "# Agent threshold tuning (development split only)",
        "",
        f"- Git HEAD: `{head}`",
        f"- Development queries: {len(queries)}",
        "- Test split used: no",
        f"- Selected thresholds: `{json.dumps(selected['thresholds'], sort_keys=True)}`",
        f"- Development P@1: {selected['p@1']:.3f}; MRR: {selected['mrr']:.3f}; mean latency: {selected['mean_latency_ms']:.1f} ms.",
        "",
        "| Grid | Thresholds | P@1 | MRR | Mean ms | Within budget |",
        "|---:|---|---:|---:|---:|:---:|",
    ]
    for item in outcomes:
        markdown.append(
            f"| {item['grid_index']} | `{json.dumps(item['thresholds'], sort_keys=True)}` | "
            f"{item['p@1']:.3f} | {item['mrr']:.3f} | {item['mean_latency_ms']:.1f} | "
            f"{'yes' if item['within_latency_budget'] else 'no'} |"
        )
    report_path.with_suffix(".md").write_text("\n".join(markdown) + "\n", encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", default="dev", choices=("dev", "test"))
    parser.add_argument("--data-dir", default="")
    args = parser.parse_args()
    if args.split != "dev":
        parser.error("Refusing to tune on the held-out test split; use --split dev.")
    tune(args.split, args.data_dir)


if __name__ == "__main__":
    main()
