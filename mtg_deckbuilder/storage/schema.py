"""Database schema initialization for local SQLite storage."""

import sqlite3


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS cards (
    scryfall_id TEXT PRIMARY KEY,
    oracle_id TEXT,
    name TEXT NOT NULL,
    mana_cost TEXT,
    cmc REAL,
    type_line TEXT,
    oracle_text TEXT,
    color_identity TEXT NOT NULL DEFAULT '[]',
    legalities TEXT NOT NULL DEFAULT '{}',
    raw TEXT NOT NULL,
    fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS collection (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scryfall_id TEXT NOT NULL,
    quantity INTEGER NOT NULL,
    foil INTEGER NOT NULL DEFAULT 0,
    condition TEXT NOT NULL DEFAULT '',
    language TEXT NOT NULL DEFAULT '',
    purchase_price REAL,
    manabox_id TEXT,
    source TEXT NOT NULL DEFAULT 'manabox',
    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scryfall_id) REFERENCES cards(scryfall_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_collection_unique
ON collection (scryfall_id, foil, condition, language);

CREATE TABLE IF NOT EXISTS decks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    format TEXT NOT NULL DEFAULT 'commander',
    commander_scryfall_id TEXT NOT NULL,
    partner_scryfall_id TEXT,
    theme_summary TEXT,
    status TEXT NOT NULL DEFAULT 'built',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS deck_cards (
    deck_id INTEGER NOT NULL,
    scryfall_id TEXT NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1,
    role TEXT NOT NULL DEFAULT 'mainboard',
    reasoning TEXT,
    FOREIGN KEY (deck_id) REFERENCES decks(id),
    FOREIGN KEY (scryfall_id) REFERENCES cards(scryfall_id)
);

CREATE TABLE IF NOT EXISTS deck_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    deck_id INTEGER,
    thread_id TEXT NOT NULL,
    user_prompt TEXT,
    commander_ids TEXT NOT NULL,
    final_state TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (deck_id) REFERENCES decks(id)
);

CREATE VIRTUAL TABLE IF NOT EXISTS cards_fts USING fts5(
    scryfall_id UNINDEXED,
    name,
    oracle_text,
    type_line
);
"""


def initialize_schema(conn: sqlite3.Connection) -> None:
    """Create all required tables, indexes, and FTS structures.

    Args:
        conn: Open SQLite connection.
    """

    conn.executescript(SCHEMA_SQL)
    _normalize_collection_text_fields_and_index(conn)
    _ensure_deck_cards_reasoning_column(conn)
    _drop_legal_commander_column(conn)
    conn.commit()


def _normalize_collection_text_fields_and_index(conn: sqlite3.Connection) -> None:
    """Normalize collection text fields and enforce the unique key index.

    Args:
        conn: Open SQLite connection.
    """

    conn.execute("UPDATE collection SET condition = '' WHERE condition IS NULL")
    conn.execute("UPDATE collection SET language = '' WHERE language IS NULL")
    conn.execute("DROP INDEX IF EXISTS idx_collection_unique")
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_collection_unique
        ON collection (scryfall_id, foil, condition, language)
        """
    )


def _ensure_deck_cards_reasoning_column(conn: sqlite3.Connection) -> None:
    """Ensure legacy databases include deck_cards.reasoning.

    Args:
        conn: Open SQLite connection.
    """

    columns = conn.execute("PRAGMA table_info(deck_cards)").fetchall()
    has_reasoning = any(row[1] == "reasoning" for row in columns)
    if not has_reasoning:
        conn.execute("ALTER TABLE deck_cards ADD COLUMN reasoning TEXT")


def _drop_legal_commander_column(conn: sqlite3.Connection) -> None:
    """Remove legacy cards.legal_commander column when present.

    Args:
        conn: Open SQLite connection.
    """

    columns = conn.execute("PRAGMA table_info(cards)").fetchall()
    has_legal_commander = any(row[1] == "legal_commander" for row in columns)
    if not has_legal_commander:
        return

    conn.execute(
        """
        CREATE TABLE cards_new (
            scryfall_id TEXT PRIMARY KEY,
            oracle_id TEXT,
            name TEXT NOT NULL,
            mana_cost TEXT,
            cmc REAL,
            type_line TEXT,
            oracle_text TEXT,
            color_identity TEXT NOT NULL DEFAULT '[]',
            legalities TEXT NOT NULL DEFAULT '{}',
            raw TEXT NOT NULL,
            fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.execute(
        """
        INSERT INTO cards_new (
            scryfall_id,
            oracle_id,
            name,
            mana_cost,
            cmc,
            type_line,
            oracle_text,
            color_identity,
            legalities,
            raw,
            fetched_at
        )
        SELECT
            scryfall_id,
            oracle_id,
            name,
            mana_cost,
            cmc,
            type_line,
            oracle_text,
            color_identity,
            legalities,
            raw,
            fetched_at
        FROM cards
        """
    )
    conn.execute("DROP TABLE cards")
    conn.execute("ALTER TABLE cards_new RENAME TO cards")
    conn.execute("INSERT INTO cards_fts(cards_fts) VALUES('rebuild')")
