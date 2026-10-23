import sqlite3
import logging

CURRENT_SCHEMA_VERSION = 2
logger = logging.getLogger(__name__)


def run_migrations(conn: sqlite3.Connection) -> None:
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > CURRENT_SCHEMA_VERSION:
        raise RuntimeError(
            f"Database schema version {version} is newer than supported version "
            f"{CURRENT_SCHEMA_VERSION}."
        )

    if version == 0:
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        legacy_tables = tables.intersection({"files", "files_fts", "access_log", "query_log"})
        if legacy_tables:
            logger.info("Baselining pre-versioned Compass database with existing tables.")
        conn.execute("PRAGMA user_version = 1")
        version = 1

    if version < 2:
        try:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS agent_trace (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    query_text TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    queried_at REAL NOT NULL,
                    plan_json TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    total_ms REAL NOT NULL,
                    n_results INTEGER NOT NULL,
                    reranked INTEGER NOT NULL,
                    relaxed_filters TEXT NOT NULL
                )
                """
            )
            conn.execute("PRAGMA user_version = 2")
            conn.commit()
        except Exception:
            conn.rollback()
            raise
