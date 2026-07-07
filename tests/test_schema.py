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
        columns = conn.execute("PRAGMA table_info(deck_cards)").fetchall()
        assert any(col[1] == "reasoning" for col in columns)
        card_columns = conn.execute("PRAGMA table_info(cards)").fetchall()
        assert all(col[1] != "legal_commander" for col in card_columns)
    finally:
        conn.close()
