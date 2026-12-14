"""SQLite initialization and first-stage unified data storage."""

import os
import sqlite3
from pathlib import Path


def database_path() -> Path:
    return Path(os.environ.get("CREATOR_RESEARCH_DB", "data/creator_research.sqlite3"))


def connect() -> sqlite3.Connection:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def initialize_database() -> None:
    with connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS platform_connections (
                platform_key TEXT PRIMARY KEY,
                status TEXT NOT NULL DEFAULT 'not_configured',
                account_label TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(platform_connections)")
        }
        if "account_label" not in columns:
            connection.execute(
                "ALTER TABLE platform_connections ADD COLUMN account_label TEXT NOT NULL DEFAULT ''"
            )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS research_projects (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS creators (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform_key TEXT NOT NULL,
                external_id TEXT NOT NULL,
                name TEXT NOT NULL DEFAULT '',
                profile_url TEXT NOT NULL DEFAULT '',
                followers INTEGER,
                raw_json TEXT NOT NULL DEFAULT '{}',
                first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(platform_key, external_id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS content_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                platform_key TEXT NOT NULL,
                external_id TEXT NOT NULL,
                project_id INTEGER REFERENCES research_projects(id),
                creator_id INTEGER REFERENCES creators(id),
                content_type TEXT NOT NULL DEFAULT 'unknown',
                title TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                source_url TEXT NOT NULL DEFAULT '',
                published_at TEXT,
                metrics_json TEXT NOT NULL DEFAULT '{}',
                raw_json TEXT NOT NULL DEFAULT '{}',
                first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                last_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(platform_key, external_id)
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_content_items_project ON content_items(project_id)"
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_content_items_creator ON content_items(creator_id)"
        )


def list_platform_connections() -> list[dict[str, str]]:
    initialize_database()
    with connect() as connection:
        rows = connection.execute(
            "SELECT platform_key, status, account_label, updated_at "
            "FROM platform_connections ORDER BY platform_key"
        ).fetchall()
    return [dict(row) for row in rows]


def save_platform_connection(
    platform_key: str, status: str, account_label: str = ""
) -> dict[str, str]:
    initialize_database()
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO platform_connections (platform_key, status, account_label)
            VALUES (?, ?, ?)
            ON CONFLICT(platform_key) DO UPDATE SET
                status = excluded.status,
                account_label = excluded.account_label,
                updated_at = CURRENT_TIMESTAMP
            """,
            (platform_key, status, account_label),
        )
        row = connection.execute(
            "SELECT platform_key, status, account_label, updated_at "
            "FROM platform_connections WHERE platform_key = ?",
            (platform_key,),
        ).fetchone()
    return dict(row)


def list_projects() -> list[dict[str, object]]:
    initialize_database()
    with connect() as connection:
        rows = connection.execute(
            "SELECT id, name, description, status, created_at, updated_at "
            "FROM research_projects ORDER BY id"
        ).fetchall()
    return [dict(row) for row in rows]


def create_project(name: str, description: str = "") -> dict[str, object]:
    initialize_database()
    with connect() as connection:
        cursor = connection.execute(
            "INSERT INTO research_projects (name, description) VALUES (?, ?)",
            (name, description),
        )
        row = connection.execute(
            "SELECT id, name, description, status, created_at, updated_at "
            "FROM research_projects WHERE id = ?",
            (cursor.lastrowid,),
        ).fetchone()
    return dict(row)
