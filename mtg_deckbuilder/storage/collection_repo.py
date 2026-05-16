"""Repository for owned collection queries and mutations."""

import sqlite3
from collections.abc import Iterable

from mtg_deckbuilder.models.collection import CollectionItem


class CollectionRepo:
    """Data access object for owned collection records."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Create repository bound to a SQLite connection.

        Args:
            conn: Open SQLite connection.
        """

        self.conn = conn

    def replace_all(self) -> None:
        """Delete all owned collection rows."""

        self.conn.execute("DELETE FROM collection")

    def bulk_upsert(self, items: Iterable[CollectionItem], merge: bool = True) -> int:
        """Insert or update collection items.

        Args:
            items: Collection items to persist.
            merge: When true, add quantities to existing rows.

        Returns:
            int: Number of processed items.
        """

        count = 0
        for item in items:
            existing = self.conn.execute(
                """
                SELECT id, quantity
                FROM collection
                WHERE scryfall_id = ?
                  AND foil = ?
                  AND COALESCE(condition, '') = COALESCE(?, '')
                  AND COALESCE(language, '') = COALESCE(?, '')
                """,
                (item.scryfall_id, int(item.foil), item.condition, item.language),
            ).fetchone()
            if existing:
                quantity = existing["quantity"] + item.quantity if merge else item.quantity
                self.conn.execute(
                    "UPDATE collection SET quantity = ?, imported_at = CURRENT_TIMESTAMP WHERE id = ?",
                    (quantity, existing["id"]),
                )
            else:
                self.conn.execute(
                    """
                    INSERT INTO collection (
                        scryfall_id, quantity, foil, condition, language,
                        purchase_price, manabox_id, source
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'manabox')
                    """,
                    (
                        item.scryfall_id,
                        item.quantity,
                        int(item.foil),
                        item.condition,
                        item.language,
                        item.purchase_price,
                        item.manabox_id,
                    ),
                )
            count += 1
        return count

    def stats(self) -> dict[str, int]:
        """Return aggregate collection statistics.

        Returns:
            dict[str, int]: Row count, unique cards, and total copies.
        """

        rows = self.conn.execute(
            """
            SELECT
                COUNT(*) AS rows_count,
                COUNT(DISTINCT scryfall_id) AS unique_cards,
                COALESCE(SUM(quantity), 0) AS total_cards
            FROM collection
            """
        ).fetchone()
        return {
            "rows": int(rows["rows_count"]),
            "unique": int(rows["unique_cards"]),
            "total": int(rows["total_cards"]),
        }

    def find_owned_commander_candidates(self) -> list[sqlite3.Row]:
        """Find collection-owned cards that can serve as commanders.

        Returns:
            list[sqlite3.Row]: Candidate commander rows with owned counts.
        """

        rows = self.conn.execute(
            """
            SELECT c.*, SUM(co.quantity) AS owned
            FROM collection co
            JOIN cards c ON c.scryfall_id = co.scryfall_id
            WHERE c.type_line LIKE '%Legendary%'
              AND (c.type_line LIKE '%Creature%' OR c.oracle_text LIKE '%can be your commander%')
            GROUP BY c.scryfall_id
            ORDER BY c.name
            """
        ).fetchall()
        return list(rows)

    def count_owned(self, scryfall_id: str) -> int:
        """Count owned copies for a specific card id.

        Args:
            scryfall_id: Card identifier.

        Returns:
            int: Total owned copies.
        """

        row = self.conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) AS total FROM collection WHERE scryfall_id = ?",
            (scryfall_id,),
        ).fetchone()
        if row is None:
            return 0
        return int(row["total"])

    def find_owned_pool_for_color_identity(self, colors: set[str], exclude_ids: set[str]) -> list[sqlite3.Row]:
        """Return legal owned cards matching commander color identity.

        Args:
            colors: Allowed color identity symbols.
            exclude_ids: Card ids excluded from the pool.

        Returns:
            list[sqlite3.Row]: Owned, legal candidate pool rows.
        """

        rows = self.conn.execute(
            """
            SELECT c.*, SUM(co.quantity) AS owned
            FROM collection co
            JOIN cards c ON c.scryfall_id = co.scryfall_id
            GROUP BY c.scryfall_id
            """
        ).fetchall()
        allowed = []
        for row in rows:
            row_colors = set(__import__("json").loads(row["color_identity"]))
            if not row_colors.issubset(colors):
                continue
            if row["scryfall_id"] in exclude_ids:
                continue
            legalities = __import__("json").loads(row["legalities"])
            if legalities.get("commander") != "legal":
                continue
            allowed.append(row)
        return allowed
