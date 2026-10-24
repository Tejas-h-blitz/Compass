from datetime import date, datetime

import pytest
import numpy as np

from backend.agent.config import AgentConfig
from backend.agent.confidence import calculate_confidence, top_three_agreement
from backend.agent.query_parser import DateFilter
from backend.agent import tools
from backend.models.db import get_db_connection, init_db, insert_or_update_file


def _add_file(path, filename, file_type, modified_at, content):
    insert_or_update_file(
        filepath=path,
        filename=filename,
        file_type=file_type,
        file_size=len(content),
        created_at=modified_at - 100,
        modified_at=modified_at,
        content=content,
    )


@pytest.fixture
def indexed_db(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPASS_DATA_DIR", str(tmp_path))
    init_db()
    _add_file(
        "C:/library/report.pdf",
        "report.pdf",
        ".pdf",
        1792454400.0,
        "annual budget figures and planning details",
    )
    _add_file(
        "C:/library/notes.txt",
        "notes.txt",
        ".txt",
        1792022400.0,
        "meeting notes about annual budget planning",
    )
    _add_file(
        "C:/library/other.pdf",
        "other.pdf",
        ".pdf",
        1789344000.0,
        "unrelated project summary",
    )
    return tmp_path


def test_metadata_filter_is_parameterized_and_orders_by_requested_date(indexed_db):
    by_type = tools.metadata_filter({"type": [".pdf"]}, limit=10)
    assert [item["filename"] for item in by_type.candidates] == [
        "report.pdf",
        "other.pdf",
    ]

    date_results = tools.metadata_filter(
        {
            "date": DateFilter(
                "modified_at",
                date(2026, 10, 19),
                date(2026, 10, 20),
            )
        },
        limit=10,
    )
    assert [item["filename"] for item in date_results.candidates] == ["report.pdf"]

    with pytest.raises(ValueError, match="Unsupported search filter"):
        tools.metadata_filter({"content": ["secret"]})
    with pytest.raises(ValueError, match="supported file extensions"):
        tools.metadata_filter({"type": [".exe"]})


def test_last_access_metadata_filter_uses_max_access_time(indexed_db):
    access_time = datetime(2026, 10, 20, 12).timestamp()
    conn = get_db_connection()
    conn.executemany(
        "INSERT INTO access_log (filepath, accessed_at) VALUES (?, ?)",
        [
            ("C:/library/report.pdf", access_time - 60),
            ("C:/library/notes.txt", access_time - 30),
            ("C:/library/notes.txt", access_time),
        ],
    )
    conn.commit()
    conn.close()
    result = tools.metadata_filter(
        {
            "date": DateFilter(
                "last_accessed",
                date(2026, 10, 20),
                date(2026, 10, 20),
            )
        },
        limit=10,
    )
    assert [item["filename"] for item in result.candidates] == [
        "notes.txt",
        "report.pdf",
    ]


def test_keyword_tool_returns_only_files_satisfying_all_filters(indexed_db):
    result = tools.keyword_tool(
        "annual budget",
        filters={"type": [".pdf"]},
        limit=10,
    )
    assert result.candidates
    assert {item["filepath"] for item in result.candidates} == {
        "C:/library/report.pdf"
    }
    assert all(item["file_type"] == ".pdf" for item in result.candidates)


def test_semantic_tool_restricts_query_and_post_filters_results(monkeypatch):
    seen = {}

    def fake_semantic(query, limit, allowed_filepaths):
        seen["allowed_filepaths"] = allowed_filepaths
        return [
            {"filepath": "C:/ok.pdf", "filename": "ok.pdf", "score": 0.8},
            {"filepath": "C:/bad.txt", "filename": "bad.txt", "score": 0.9},
        ]

    monkeypatch.setattr(tools, "legacy_semantic_search", fake_semantic)
    monkeypatch.setattr(
        tools,
        "_allowed_paths",
        lambda filters, limit, timezone: (["C:/ok.pdf"], []),
    )
    result = tools.semantic_tool("budget", filters={"type": [".pdf"]}, limit=5)
    assert seen["allowed_filepaths"] == ["C:/ok.pdf"]
    assert [item["filepath"] for item in result.candidates] == ["C:/ok.pdf"]


def test_semantic_tool_returns_valid_matches_for_three_or_fewer_allowed_files(
    indexed_db, monkeypatch
):
    import chromadb
    from backend.search import semantic_search as semantic_module

    client = chromadb.EphemeralClient()
    collection = client.create_collection(
        name="selective-filter-test",
        metadata={"hnsw:space": "cosine"},
    )
    collection.add(
        ids=["report-chunk", "other-chunk", "notes-chunk"],
        embeddings=[[1.0, 0.0], [0.8, 0.2], [0.99, 0.01]],
        metadatas=[
            {"filepath": "C:/library/report.pdf", "filename": "report.pdf", "chunk_idx": 0},
            {"filepath": "C:/library/other.pdf", "filename": "other.pdf", "chunk_idx": 0},
            {"filepath": "C:/library/notes.txt", "filename": "notes.txt", "chunk_idx": 0},
        ],
        documents=[
            "annual budget figures and planning details",
            "project summary and schedule",
            "meeting notes about annual budget planning",
        ],
    )

    class RecordingCollection:
        def __init__(self):
            self.where = None

        def count(self):
            return collection.count()

        def query(self, query_embeddings, n_results, include, where=None):
            self.where = where
            return collection.query(
                query_embeddings=query_embeddings,
                n_results=n_results,
                include=include,
                where=where,
            )

    class FakeModel:
        def encode(self, texts):
            return np.asarray([[0.1, 0.2] for _ in texts])

    recording_collection = RecordingCollection()
    monkeypatch.setattr(
        semantic_module, "get_chroma_collection", lambda: recording_collection
    )
    monkeypatch.setattr(semantic_module, "get_transformer_model", lambda: FakeModel())

    result = tools.semantic_tool("annual budget", {"type": [".pdf"]}, limit=5)
    allowed = {"C:/library/report.pdf", "C:/library/other.pdf"}
    assert 0 < len(result.candidates) <= 3
    assert {candidate["filepath"] for candidate in result.candidates} <= allowed
    assert all(candidate["file_type"] == ".pdf" for candidate in result.candidates)
    assert set(recording_collection.where["filepath"]["$in"]) == allowed


def test_hybrid_tool_preserves_component_evidence_and_filter_scope(monkeypatch):
    monkeypatch.setattr(
        tools,
        "keyword_tool",
        lambda query, filters, limit, timezone: tools.ToolResult(
            [{"filepath": "C:/a.pdf", "filename": "a.pdf", "score": 1.0}],
            1,
        ),
    )
    monkeypatch.setattr(
        tools,
        "semantic_tool",
        lambda query, filters, limit, timezone: tools.ToolResult(
            [
                {
                    "filepath": "C:/a.pdf",
                    "filename": "a.pdf",
                    "score": 0.6,
                    "content_preview": "best passage",
                },
                {"filepath": "C:/b.pdf", "filename": "b.pdf", "score": 0.8},
            ],
            1,
        ),
    )
    result = tools.hybrid_fuse_tool("budget", filters={"type": [".pdf"]})
    assert [item["filepath"] for item in result.candidates] == [
        "C:/a.pdf",
        "C:/b.pdf",
    ]
    assert result.candidates[0]["score"] == 0.8
    assert result.candidates[0]["content_preview"] == "best passage"
    assert result.candidates[0]["evidence"] == {
        "kw_score": 1.0,
        "kw_rank": 1,
        "sem_score": 0.6,
        "sem_rank": 1,
    }


def test_agent_stops_on_exact_filename_match(indexed_db, monkeypatch):
    from backend.agent.agent import run_agent_search

    candidate = {
        "id": 1,
        "filepath": "C:/library/report.pdf",
        "filename": "report.pdf",
        "file_type": ".pdf",
        "file_size": 20,
        "modified_at": 1792454400.0,
        "score": 0.4,
        "strategy": "keyword",
    }
    calls = []

    def keyword(query, filters, limit):
        calls.append("keyword")
        return tools.ToolResult([dict(candidate)], 1.0)

    def unexpected(*args, **kwargs):
        raise AssertionError("A confident exact-filename search must stop early.")

    monkeypatch.setattr(tools, "keyword_tool", keyword)
    monkeypatch.setattr(tools, "semantic_tool", unexpected)
    monkeypatch.setattr(tools, "hybrid_fuse_tool", unexpected)
    monkeypatch.setattr(tools, "rerank", unexpected)

    result = run_agent_search("report.pdf", limit=5, personalize=False)
    assert calls == ["keyword"]
    assert result["strategy"] == "keyword"
    assert result["trace"][0]["decision"] == "stop"
    assert result["results"][0]["why"]


def test_agent_escalates_then_reranks_low_confidence_results(indexed_db, monkeypatch):
    from backend.agent.agent import run_agent_search

    def low_result(strategy):
        return tools.ToolResult(
            [{
                "id": 1,
                "filepath": "C:/library/report.pdf",
                "filename": "report.pdf",
                "file_type": ".pdf",
                "score": 0.2,
                "strategy": strategy,
            }],
            1.0,
        )

    monkeypatch.setattr(tools, "keyword_tool", lambda *a, **k: low_result("keyword"))
    monkeypatch.setattr(tools, "semantic_tool", lambda *a, **k: low_result("semantic"))
    monkeypatch.setattr(tools, "hybrid_fuse_tool", lambda *a, **k: low_result("hybrid"))
    monkeypatch.setattr(
        tools,
        "rerank",
        lambda query, candidates, config: tools.ToolResult(
            [{**candidates[0], "score": 0.8, "reranked": True}],
            2.0,
        ),
    )

    result = run_agent_search("find annual budget planning", limit=5, personalize=False)
    assert [step["tool"] for step in result["trace"]] == [
        "keyword_search",
        "semantic_search",
        "hybrid_fuse",
        "rerank",
    ]
    assert result["reranked"] is True


def test_confidence_normalizes_scores_and_calculates_agreement():
    keyword = [
        {"filepath": "a", "filename": "budget.pdf", "score": 0.9},
        {"filepath": "b", "filename": "other.pdf", "score": 0.7},
    ]
    semantic = [
        {"filepath": "a", "score": 0.8},
        {"filepath": "c", "score": 0.6},
    ]
    signals = calculate_confidence(
        keyword,
        "budget.pdf",
        keyword_candidates=keyword,
        semantic_candidates=semantic,
    )
    assert signals.top1 == 0.9
    assert signals.margin == pytest.approx(0.2)
    assert signals.exact_filename_hit
    assert signals.result_count == 2
    assert signals.agreement == pytest.approx(1 / 3)
    assert top_three_agreement(keyword, semantic) == pytest.approx(1 / 3)


def test_reranker_sorts_top_k_and_converts_logits(monkeypatch):
    class FakeCrossEncoder:
        def predict(self, pairs, batch_size, show_progress_bar):
            assert pairs == [
                ("query", "first.txt\none"),
                ("query", "second.txt\ntwo"),
            ]
            assert batch_size == 16
            assert show_progress_bar is False
            return [-2.0, 2.0]

    monkeypatch.setattr(tools, "_reranker", None)
    candidates = [
        {"filename": "first.txt", "content_preview": "one", "score": 0.8},
        {"filename": "second.txt", "content_preview": "two", "score": 0.7},
        {"filename": "tail.txt", "content_preview": "three", "score": 0.6},
    ]
    result = tools.rerank(
        "query",
        candidates,
        config=AgentConfig(rerank_top_k=2),
        model_loader=FakeCrossEncoder,
    )
    assert [item["filename"] for item in result.candidates] == [
        "second.txt",
        "first.txt",
        "tail.txt",
    ]
    assert result.candidates[0]["score"] == pytest.approx(1 / (1 + 2.718281828459045 ** -2))
    assert result.candidates[1]["evidence"]["rerank_rank"] == 2
    assert result.candidates[2]["reranked"] is False


def test_offline_reranker_skips_without_failing(monkeypatch):
    monkeypatch.setattr(tools, "_reranker", None)
    candidates = [{"filename": "budget.pdf", "score": 0.7}]

    def offline_loader():
        raise OSError("model weights unavailable offline")

    result = tools.rerank(
        "budget",
        candidates,
        config=AgentConfig(),
        model_loader=offline_loader,
    )
    assert result.candidates == candidates
    assert result.notes == ["reranker unavailable: OSError"]


def test_tool_registry_exposes_expected_tools():
    assert set(tools.TOOL_REGISTRY) == {
        "metadata_filter",
        "keyword_search",
        "semantic_search",
        "hybrid_fuse",
        "rerank",
    }
