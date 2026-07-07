"""SQLite connection helpers."""

import sqlite3
from pathlib import Path


def get_connection(db_path: Path, autocommit: bool = False) -> sqlite3.Connection:
    """Create a configured SQLite connection for the application.

    Args:
        db_path: Filesystem path to the SQLite database.
        autocommit: When true, enable SQLite autocommit mode.

    Returns:
        sqlite3.Connection: Connection configured with row dict access and pragmas.
    """

    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, isolation_level=None if autocommit else "")
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn
