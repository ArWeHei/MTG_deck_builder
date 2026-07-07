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

    def delete_all(self) -> None:
        """Delete all owned collection rows."""

        self.conn.execute("DELETE FROM collection")

    def bulk_upsert(self, items: list[CollectionItem], merge: bool = True) -> int:
        """Insert or update collection items to the collection table.

        Args:
            items: Collection items to persist. Must be a list.
            merge: When true, add quantities to existing rows.

        Returns:
            int: Number of processed items.

        Note:
            Consider reintroducing manual chunking for very large datasets to avoid potential
            performance issues with `executemany` in SQLite.
        """

        if not items:
            return 0

        # Collapse duplicate keys in one import batch to reduce DB conflict work.
        aggregated: dict[tuple[str, int, str, str, str], CollectionItem] = {}
        for item in items:
            condition = (item.condition or "").strip()
            language = (item.language or "").strip()
            key = (item.scryfall_id, int(item.foil), condition, language, item.manabox_id)
            existing = aggregated.get(key)
            if existing is None:
                aggregated[key] = CollectionItem(
                    scryfall_id=item.scryfall_id,
                    quantity=item.quantity,
                    foil=item.foil,
                    condition=condition,
                    language=language,
                    purchase_price=item.purchase_price,
                    manabox_id=item.manabox_id,
                )
                continue

            if merge:
                existing.quantity += item.quantity
            else:
                # Preserve replace-mode behavior where the latest row wins.
                existing.quantity = item.quantity

            if item.purchase_price is not None:
                existing.purchase_price = item.purchase_price
            if item.manabox_id:
                existing.manabox_id = item.manabox_id

        rows = [
            (
                item.scryfall_id,
                item.quantity,
                int(item.foil),
                item.condition or "",
                item.language or "",
                item.purchase_price,
                item.manabox_id,
            )
            for item in aggregated.values()
        ]

        quantity_expr = "collection.quantity + excluded.quantity" if merge else "excluded.quantity"
        self.conn.executemany(
            f"""
            INSERT INTO collection (
                scryfall_id, quantity, foil, condition, language,
                purchase_price, manabox_id
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?
            )
            ON CONFLICT(scryfall_id, foil, condition, language, manabox_id) DO UPDATE SET
                quantity = {quantity_expr},
                imported_at = CURRENT_TIMESTAMP
            """,
            rows,
        )

        return len(items)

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
            WITH owned_cards AS (
                SELECT
                    c.*,
                    SUM(co.quantity) AS owned,
                    lower(
                        trim(
                            CASE
                                WHEN instr(COALESCE(c.type_line, ''), '//') > 0
                                THEN substr(COALESCE(c.type_line, ''), 1, instr(COALESCE(c.type_line, ''), '//') - 1)
                                ELSE COALESCE(c.type_line, '')
                            END
                        )
                    ) AS front_type_line
                FROM collection co
                JOIN cards c ON c.scryfall_id = co.scryfall_id
                GROUP BY c.scryfall_id
            )
            SELECT *
            FROM owned_cards
            WHERE instr(front_type_line, 'legendary') > 0
              AND (
                  instr(front_type_line, 'creature') > 0
                  OR instr(front_type_line, 'vehicle') > 0
                  OR instr(front_type_line, 'spacecraft') > 0
              )
            ORDER BY name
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

    def query_owned_pool(
        self,
        *,
        color_identity: set[str],
        exclude_ids: set[str],
        card_types: list[str] | None = None,
        oracle_keywords: list[str] | None = None,
        cmc_min: int | None = None,
        cmc_max: int | None = None,
        text_search: str | None = None,
        limit: int = 32,
    ) -> list[sqlite3.Row]:
        """Query owned and legal pool cards with optional filter constraints.

        Args:
            color_identity: Allowed color identity symbols.
            exclude_ids: Card ids excluded from results.
            card_types: Optional type filters matched against ``type_line``.
            oracle_keywords: Optional oracle-text keyword filters (AND semantics).
            cmc_min: Optional inclusive minimum CMC.
            cmc_max: Optional inclusive maximum CMC.
            text_search: Optional free-text filter over name, oracle text, and type line.
            limit: Maximum number of rows to return (capped at 32).

        Returns:
            list[sqlite3.Row]: Matching card rows.
        """

        pool = self.find_owned_pool_for_color_identity(color_identity, exclude_ids)
        type_filters = [value.strip().lower() for value in (card_types or []) if value.strip()]
        keyword_filters = [value.strip().lower() for value in (oracle_keywords or []) if value.strip()]
        query = (text_search or "").strip().lower()
        bounded_limit = max(1, min(limit, 32))

        filtered: list[sqlite3.Row] = []
        for row in pool:
            name = (row["name"] or "").lower()
            type_line = (row["type_line"] or "").lower()
            oracle_text = (row["oracle_text"] or "").lower()
            cmc = row["cmc"]

            if type_filters and not any(card_type in type_line for card_type in type_filters):
                continue
            if keyword_filters and not all(keyword in oracle_text for keyword in keyword_filters):
                continue
            if cmc_min is not None and (cmc is None or cmc < cmc_min):
                continue
            if cmc_max is not None and (cmc is None or cmc > cmc_max):
                continue
            if query and query not in f"{name} {type_line} {oracle_text}":
                continue

            filtered.append(row)

        filtered.sort(key=lambda r: (r["cmc"] is None, r["cmc"] or 0, r["name"]))
        return filtered[:bounded_limit]
