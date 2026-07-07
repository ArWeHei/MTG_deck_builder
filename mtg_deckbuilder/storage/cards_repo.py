"""Repository for card cache persistence and lookup."""

import json
import sqlite3
from typing import Any


class CardsRepo:
    """Data access object for card records and FTS index."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Create repository bound to a SQLite connection.

        Args:
            conn: Open SQLite connection.
        """

        self.conn = conn

    def upsert_cards(self, cards: list[dict[str, Any]]) -> None:
        """Insert or update cards and synchronize the FTS index.

        Args:
            cards: Raw Scryfall card payloads.

        Note:
            This method uses executemany with upsert logic for efficient batch processing and to ensure
            the FTS index remains consistent with the cards table. In the future, consider using a single
            UPSERT with a VALUES clause if supported by the SQLite version in use for better efficiency.
        """

        if not cards:
            return

        card_rows = [
            (
                card["id"],
                card.get("oracle_id"),
                card.get("name"),
                card.get("mana_cost"),
                card.get("cmc"),
                card.get("type_line"),
                card.get("oracle_text"),
                json.dumps(card.get("color_identity", [])),
                json.dumps(card.get("legalities", {})),
                json.dumps(card),
            )
            for card in cards
        ]
        self.conn.executemany(
            """
            INSERT INTO cards (
                scryfall_id, oracle_id, name, mana_cost, cmc, type_line,
                oracle_text, color_identity, legalities, raw
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(scryfall_id) DO UPDATE SET
                oracle_id=excluded.oracle_id,
                name=excluded.name,
                mana_cost=excluded.mana_cost,
                cmc=excluded.cmc,
                type_line=excluded.type_line,
                oracle_text=excluded.oracle_text,
                color_identity=excluded.color_identity,
                legalities=excluded.legalities,
                raw=excluded.raw,
                fetched_at=CURRENT_TIMESTAMP
            """,
            card_rows,
        )

        fts_rows = [
            (
                card["id"],
                card["id"],
                card.get("name", ""),
                card.get("oracle_text", ""),
                card.get("type_line", ""),
            )
            for card in cards
        ]
        self.conn.executemany(
            """
            INSERT OR REPLACE INTO cards_fts (rowid, scryfall_id, name, oracle_text, type_line)
            VALUES (
                (SELECT rowid FROM cards WHERE scryfall_id = ?),
                ?, ?, ?, ?
            )
            """,
            fts_rows,
        )

    def get_card(self, scryfall_id: str) -> sqlite3.Row | None:
        """Fetch a card by Scryfall id.

        Args:
            scryfall_id: Card identifier.

        Returns:
            sqlite3.Row | None: Matching row when found.
        """

        row = self.conn.execute("SELECT * FROM cards WHERE scryfall_id = ?", (scryfall_id,)).fetchone()
        return row

    def get_card_by_name(self, name: str) -> sqlite3.Row | None:
        """Fetch the first exact case-insensitive card name match.

        Args:
            name: Card name.

        Returns:
            sqlite3.Row | None: Matching row when found.
        """

        row = self.conn.execute(
            "SELECT * FROM cards WHERE lower(name) = lower(?) LIMIT 1", (name,)
        ).fetchone()
        return row

    def search_cards(self, query: str, limit: int = 50) -> list[sqlite3.Row]:
        """Search cards using SQLite FTS.

        Args:
            query: FTS query expression.
            limit: Maximum number of rows to return.

        Returns:
            list[sqlite3.Row]: Matching card rows.
        """

        rows = self.conn.execute(
            """
            SELECT c.*
            FROM cards_fts f
            JOIN cards c ON c.rowid = f.rowid
            WHERE cards_fts MATCH ?
            LIMIT ?
            """,
            (query, limit),
        ).fetchall()
        return list(rows)

    def get_cards_by_ids(self, ids: list[str]) -> list[sqlite3.Row]:
        """Fetch cards by a set of Scryfall ids.

        Args:
            ids: Card ids to load.

        Returns:
            list[sqlite3.Row]: Matching rows.
        """

        if not ids:
            return []
        placeholders = ",".join(["?"] * len(ids))
        rows = self.conn.execute(
            f"SELECT * FROM cards WHERE scryfall_id IN ({placeholders})", ids
        ).fetchall()
        return list(rows)
