import pytest

from eval import run_agent_eval
from eval.run_agent_eval import (
    _bootstrap,
    _claim_test_split,
    _measure_query,
    _metric_row,
    _paired_bootstrap,
)
from tools.tune_agent_thresholds import tune


def test_evaluation_metrics_use_literal_expected_files():
    result = {
        "results": [
            {"filename": "first.pdf"},
            {"filename": "second.pdf"},
            {"filename": "third.pdf"},
        ],
        "latency_ms": 4.0,
        "trace": [{"tool": "keyword_search"}],
    }
    query = {
        "query": "annual report",
        "expected": ["second.pdf", "third.pdf"],
        "category": "short_keyword",
    }

    metrics = _metric_row(result, query)

    assert metrics["p@1"] == 0.0
    assert metrics["p@3"] == pytest.approx(2 / 3)
    assert metrics["recall@3"] == 1.0
    assert metrics["mrr"] == 0.5
    assert metrics["ndcg@5"] == pytest.approx((1 / 2 + 1 / 3) / (1 + 1 / 2))


def test_rerank_metric_counts_only_successful_reranks():
    query = {"query": "search", "expected": [], "category": "short_keyword"}
    skipped = _metric_row(
        {
            "results": [],
            "trace": [{"tool": "rerank", "decision": "skipped: budget exhausted"}],
        },
        query,
    )
    completed = _metric_row(
        {"results": [], "trace": [{"tool": "rerank", "decision": "reranked"}]},
        query,
    )

    assert skipped["rerank_invoked"] == 0.0
    assert completed["rerank_invoked"] == 1.0


def test_bootstrap_is_deterministic_and_paired_output_is_shaped():
    values = [0.0, 0.5, 1.0]
    assert _bootstrap(values, seed=17) == _bootstrap(values, seed=17)
    comparison = _paired_bootstrap([1, 1, 0], [0, 1, 0], seed=18)
    assert set(comparison) == {"mean_difference", "ci95_low", "ci95_high", "p_value"}
    assert comparison["mean_difference"] == pytest.approx(1 / 3)


def test_tuning_rejects_non_dev_splits():
    with pytest.raises(ValueError, match="restricted to --split dev"):
        tune("test")


def test_held_out_split_can_only_be_claimed_once(tmp_path, monkeypatch):
    monkeypatch.setattr("eval.run_agent_eval.REPORTS_DIR", tmp_path)

    _claim_test_split()

    with pytest.raises(RuntimeError, match="already started"):
        _claim_test_split()


def test_evaluation_rejects_zero_repeats():
    with pytest.raises(ValueError, match="at least one"):
        run_agent_eval.run("dev", repeats=0)


def test_query_measurement_runs_only_the_requested_warm_measurements(monkeypatch):
    calls = []

    def fake_call(system, query, config):
        calls.append(system)
        return {"results": [], "trace": [], "latency_ms": 1.0}

    monkeypatch.setattr("eval.run_agent_eval._call", fake_call)

    _measure_query("keyword", {"query": "sample"}, repeats=1)

    assert calls == ["keyword"]


def test_exact_filename_type_filter_labels_are_explicit():
    from eval.run_agent_eval import load_queries

    supported = {".pdf", ".docx", ".md", ".txt", ".csv", ".json"}
    examples = [
        query for query in load_queries("all")
        if query["category"] == "exact_filename"
    ]

    assert len(examples) == 20
    for query in examples:
        extension = query["query"][query["query"].rfind("."):].lower()
        expected_type = extension if extension in supported else None
        assert query["expected_filters"].get("type") == expected_type
