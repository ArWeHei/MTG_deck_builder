"""Repository for persisted decks and run metadata."""

import json
import sqlite3
from typing import Any

from mtg_deckbuilder.models.deck import DeckResult


class DecksRepo:
    """Data access object for deck entities and deck runs."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        """Create repository bound to a SQLite connection.

        Args:
            conn: Open SQLite connection.
        """

        self.conn = conn

    def save_deck(self, deck: DeckResult) -> int:
        """Persist a built deck and its cards.

        Args:
            deck: Deck result to persist.

        Returns:
            int: Newly created deck id.
        """

        commander = deck.commander_ids[0] if deck.commander_ids else ""
        partner = deck.commander_ids[1] if len(deck.commander_ids) > 1 else None
        cur = self.conn.execute(
            """
            INSERT INTO decks (name, format, commander_scryfall_id, partner_scryfall_id, theme_summary, status)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (deck.name, deck.format, commander, partner, None, "built"),
        )
        deck_id = int(cur.lastrowid)
        for card in deck.cards:
            self.conn.execute(
                """
                INSERT INTO deck_cards (deck_id, scryfall_id, quantity, role, reasoning)
                VALUES (?, ?, ?, ?, ?)
                """,
                (deck_id, card.scryfall_id, card.quantity, card.role, card.reasoning),
            )
        return deck_id

    def list_decks(self) -> list[sqlite3.Row]:
        """List saved decks ordered by most recent.

        Returns:
            list[sqlite3.Row]: Deck rows.
        """

        rows = self.conn.execute("SELECT * FROM decks ORDER BY created_at DESC").fetchall()
        return list(rows)

    def get_deck(self, deck_id: int) -> tuple[sqlite3.Row | None, list[sqlite3.Row]]:
        """Fetch one deck and its card rows.

        Args:
            deck_id: Deck identifier.

        Returns:
            tuple[sqlite3.Row | None, list[sqlite3.Row]]: Deck row and associated cards.
        """

        deck = self.conn.execute("SELECT * FROM decks WHERE id = ?", (deck_id,)).fetchone()
        cards = self.conn.execute("SELECT * FROM deck_cards WHERE deck_id = ?", (deck_id,)).fetchall()
        return deck, list(cards)

    def record_run(
        self,
        *,
        thread_id: str,
        user_prompt: str,
        commander_ids: list[str],
        final_state: dict[str, Any],
        deck_id: int | None,
    ) -> None:
        """Persist metadata for one graph run.

        Args:
            thread_id: Graph thread identifier.
            user_prompt: Original user guidance.
            commander_ids: Commander ids used in the run.
            final_state: Final graph state payload.
            deck_id: Optional associated saved deck id.
        """

        self.conn.execute(
            """
            INSERT INTO deck_runs (deck_id, thread_id, user_prompt, commander_ids, final_state)
            VALUES (?, ?, ?, ?, ?)
            """,
            (deck_id, thread_id, user_prompt, json.dumps(commander_ids), json.dumps(final_state)),
        )
