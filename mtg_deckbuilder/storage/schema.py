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
    condition TEXT,
    language TEXT,
    purchase_price REAL,
    manabox_id TEXT,
    source TEXT NOT NULL DEFAULT 'manabox',
    imported_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (scryfall_id) REFERENCES cards(scryfall_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_collection_unique
ON collection (scryfall_id, foil, COALESCE(condition, ''), COALESCE(language, ''));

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
    conn.commit()
