import sqlite3

import pytest

from backend.agent.config import AgentConfig, SEARCH_MODES, validate_search_mode
from backend.models.migrations import run_migrations
from backend.search.generation import get_generations
from backend.search.result_cache import ResultCacheKey, SearchResultCache
from fastapi import HTTPException


def test_migrations_baseline_existing_database_without_data_loss(tmp_path):
    database_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(database_path)
    conn.execute(
        """
        CREATE TABLE files (
            id INTEGER PRIMARY KEY,
            filepath TEXT NOT NULL,
            filename TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO files (filepath, filename) VALUES (?, ?)",
        ("C:/docs/notes.txt", "notes.txt"),
    )
    conn.commit()

    run_migrations(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    assert conn.execute("SELECT filepath, filename FROM files").fetchone() == (
        "C:/docs/notes.txt",
        "notes.txt",
    )
    assert conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'agent_trace'"
    ).fetchone()

    run_migrations(conn)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    conn.close()


def test_migrations_reject_database_from_a_newer_version(tmp_path):
    conn = sqlite3.connect(tmp_path / "future.db")
    conn.execute("PRAGMA user_version = 99")
    with pytest.raises(RuntimeError, match="newer than supported"):
        run_migrations(conn)
    conn.close()


def test_agent_config_loads_defaults_and_rejects_invalid_values(tmp_path):
    assert AgentConfig.load(tmp_path / "missing.json") == AgentConfig()
    assert AgentConfig.load().rerank_top_k == 20

    config_path = tmp_path / "config.json"
    config_path.write_text('{"rerank_top_k": 31}', encoding="utf-8")
    with pytest.raises(ValueError, match="rerank_top_k"):
        AgentConfig.load(str(config_path))

    assert SEARCH_MODES == ("agent", "router", "hybrid", "keyword", "semantic")
    assert validate_search_mode("agent")
    assert not validate_search_mode("automatic")


def test_result_cache_slices_stably_copies_entries_and_expires():
    now = [0.0]
    cache = SearchResultCache(ttl_seconds=60, clock=lambda: now[0])
    key = ResultCacheKey("annual budget", "agent", False, (), 2, 3)
    candidates = [{"filename": "budget.pdf"}, {"filename": "forecast.xlsx"}]

    cache.set(key, candidates)
    candidates[0]["filename"] = "mutated.pdf"
    assert cache.get_page(key, 1) == [{"filename": "budget.pdf"}]
    assert cache.get_page(key, 2) == [
        {"filename": "budget.pdf"},
        {"filename": "forecast.xlsx"},
    ]

    now[0] = 60.0
    assert cache.get(key) is None


def test_result_cache_key_includes_filters_and_generations():
    cache = SearchResultCache()
    base = ResultCacheKey("invoice", "agent", True, (), 1, 1)
    cache.set(base, [{"filename": "invoice.pdf"}])

    changed_index = ResultCacheKey("invoice", "agent", True, (), 2, 1)
    changed_access = ResultCacheKey("invoice", "agent", True, (), 1, 2)
    changed_filter = ResultCacheKey("invoice", "agent", True, ("date",), 1, 1)
    assert cache.get(changed_index) is None
    assert cache.get(changed_access) is None
    assert cache.get(changed_filter) is None


def test_file_and_access_writes_bump_generations(monkeypatch, tmp_path):
    monkeypatch.setenv("COMPASS_DATA_DIR", str(tmp_path))
    from backend.models.db import init_db, insert_or_update_file, log_file_access

    init_db()
    before_index, before_access = get_generations()
    insert_or_update_file(
        filepath="C:/docs/notes.txt",
        filename="notes.txt",
        file_type=".txt",
        file_size=4,
        created_at=1.0,
        modified_at=2.0,
        content="note",
    )
    after_insert = get_generations()
    assert after_insert[0] == before_index + 1
    assert after_insert[1] == before_access

    log_file_access("C:/docs/notes.txt")
    after_access = get_generations()
    assert after_access[0] == after_insert[0]
    assert after_access[1] == before_access + 1


def test_search_api_validates_modes_and_filter_names(monkeypatch):
    from backend import main

    calls = []

    def fake_search(query, limit, personalize, force_strategy):
        calls.append((query, limit, personalize, force_strategy))
        return {"query": query, "strategy_chosen": force_strategy or "keyword", "results": []}

    monkeypatch.setattr(main, "route_and_search", fake_search)
    response = main.api_search(
        "quarterly report",
        limit=6,
        personalize=False,
        mode="semantic",
        ignore_filters="date,type,date",
    )
    assert response["mode"] == "semantic"
    assert response["ignore_filters"] == ["date", "type"]
    assert calls == [("quarterly report", 6, False, "semantic")]

    with pytest.raises(HTTPException) as invalid_mode:
        main.api_search("query", mode="routerr")
    assert invalid_mode.value.status_code == 400

    with pytest.raises(HTTPException) as invalid_filter:
        main.api_search("query", mode="keyword", ignore_filters="content")
    assert invalid_filter.value.status_code == 400
