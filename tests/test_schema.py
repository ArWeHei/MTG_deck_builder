"""Schema initialization tests."""

from mtg_deckbuilder.storage.db import get_connection
from mtg_deckbuilder.storage.schema import initialize_schema


def test_schema_bootstraps(tmp_path):
    """Verify schema bootstrap creates the cards table."""

    db = tmp_path / "test.db"
    conn = get_connection(db)
    try:
        initialize_schema(conn)
        row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='cards'").fetchone()
        assert row is not None
    finally:
        conn.close()
