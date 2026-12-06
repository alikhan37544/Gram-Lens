"""SQLite connection helpers, transactions, and schema initialization."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

from app.config import REPO_ROOT, Settings
from app.db.ddl import APP_SCHEMA_VERSION, DDL_STATEMENTS


def database_path(settings: Settings) -> Path:
    """Resolve `sqlite:///` URLs relative to the repo root (not the CWD)."""

    url = settings.database_url
    if not url.startswith("sqlite:///"):
        raise RuntimeError("DATABASE_URL must be a sqlite:/// URL")
    raw = url[len("sqlite:///") :]
    path = Path(raw)
    if not path.is_absolute():
        path = REPO_ROOT / path
    return path.resolve()


def _configure(conn: sqlite3.Connection, *, writable: bool) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    if writable:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")


def connect(settings: Settings) -> sqlite3.Connection:
    path = database_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5.0, check_same_thread=False)
    _configure(conn, writable=True)
    return conn


def connect_readonly(path: Path) -> sqlite3.Connection:
    """Open a SQLite file read-only. Missing files raise FileNotFoundError."""

    resolved = path.expanduser().resolve()
    if not resolved.exists():
        raise FileNotFoundError(str(resolved))
    uri = f"file:{quote(resolved.as_posix())}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=5.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


@contextmanager
def transaction(settings: Settings) -> Iterator[sqlite3.Connection]:
    conn = connect(settings)
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


@contextmanager
def read_connection(settings: Settings) -> Iterator[sqlite3.Connection]:
    conn = connect(settings)
    try:
        yield conn
    finally:
        conn.close()


def schema_version(settings: Settings) -> str | None:
    conn = connect(settings)
    try:
        return schema_version_conn(conn)
    finally:
        conn.close()


def schema_version_conn(conn: sqlite3.Connection) -> str | None:
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='app_meta'"
    ).fetchone()
    if not row:
        return None
    row = conn.execute("SELECT value FROM app_meta WHERE key='schema_version'").fetchone()
    return str(row["value"]) if row else None


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return str(row["value"]) if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO app_meta(key, value) VALUES(?, ?)",
        (key, value),
    )


def init_db(settings: Settings) -> None:
    """Create the schema if missing and refuse to run against a newer version."""

    conn = connect(settings)
    try:
        existing = schema_version_conn(conn)
        if existing is not None and existing != APP_SCHEMA_VERSION:
            raise RuntimeError(
                f"App database schema version {existing} does not match code "
                f"{APP_SCHEMA_VERSION}; run `make migrate` before starting the API"
            )
        for statement in DDL_STATEMENTS:
            conn.execute(statement)
        conn.execute(
            "INSERT OR REPLACE INTO app_meta(key, value) VALUES('schema_version', ?)",
            (APP_SCHEMA_VERSION,),
        )
        conn.commit()
    finally:
        conn.close()
