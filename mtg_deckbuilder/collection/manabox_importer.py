"""Import utilities for ManaBox CSV exports."""

import asyncio
import csv
from dataclasses import dataclass
from pathlib import Path

from mtg_deckbuilder.cards.scryfall_client import ScryfallClient
from mtg_deckbuilder.models.collection import CollectionItem
from mtg_deckbuilder.storage.cards_repo import CardsRepo
from mtg_deckbuilder.storage.collection_repo import CollectionRepo


@dataclass
class ImportResult:
    """Summary statistics for one CSV import run.

    Attributes:
        rows_processed: Number of valid rows imported.
        unique_cards: Number of unique Scryfall ids processed.
    """

    rows_processed: int
    unique_cards: int


def _parse_bool(value: str | None) -> bool:
    """Parse common truthy values from CSV columns.

    Args:
        value: Raw CSV field value.

    Returns:
        bool: True when the value indicates a truthy flag.
    """

    return (value or "").strip().lower() in {"true", "yes", "1", "foil"}


def _parse_float(value: str | None) -> float | None:
    """Parse a floating-point number from a CSV field.

    Args:
        value: Raw CSV field value.

    Returns:
        float | None: Parsed float value, or None for empty/invalid values.
    """

    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _parse_quantity(value: str | None) -> int:
    """Parse quantity with a minimum value of one.

    Args:
        value: Raw CSV quantity field.

    Returns:
        int: Parsed quantity, clamped to at least one.
    """

    text = (value or "1").strip()
    try:
        qty = int(text)
    except ValueError:
        return 1
    return max(1, qty)


def _read_csv_rows(csv_path: Path) -> list[CollectionItem]:
    """Read ManaBox CSV rows into normalized collection items.

    Args:
        csv_path: Path to the CSV file.

    Returns:
        list[CollectionItem]: Parsed collection rows with valid Scryfall ids.
    """

    items: list[CollectionItem] = []
    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            scryfall_id = (row.get("Scryfall ID") or "").strip()
            if not scryfall_id:
                continue
            items.append(
                CollectionItem(
                    scryfall_id=scryfall_id,
                    quantity=_parse_quantity(row.get("Quantity")),
                    foil=_parse_bool(row.get("Foil")),
                    condition=(row.get("Condition") or "").strip() or None,
                    language=(row.get("Language") or "").strip() or None,
                    purchase_price=_parse_float(row.get("Purchase price")),
                    manabox_id=(row.get("ManaBox ID") or "").strip() or None,
                )
            )
    return items


async def _hydrate_cards(client: ScryfallClient, cards_repo: CardsRepo, ids: list[str]) -> None:
    """Fetch and cache card details for the provided ids.

    Args:
        client: Async Scryfall API client.
        cards_repo: Repository used to persist fetched cards.
        ids: Scryfall ids to fetch.
    """

    chunk_size = 75
    unique_ids = sorted(set(ids))
    for idx in range(0, len(unique_ids), chunk_size):
        chunk = unique_ids[idx : idx + chunk_size]
        data = await client.get_cards_collection(chunk)
        for card in data:
            cards_repo.upsert_card(card)


def import_manabox_csv(
    *,
    csv_path: Path,
    cards_repo: CardsRepo,
    collection_repo: CollectionRepo,
    scryfall_client: ScryfallClient,
    mode: str,
) -> ImportResult:
    """Import a ManaBox CSV file and persist owned-card rows.

    Args:
        csv_path: Path to the source CSV file.
        cards_repo: Card repository for local card cache updates.
        collection_repo: Repository for owned collection records.
        scryfall_client: Scryfall API client used to hydrate missing card data.
        mode: Import mode, either merge or replace.

    Returns:
        ImportResult: Aggregate import statistics.

    Raises:
        ValueError: If mode is not merge or replace.
    """

    if mode not in {"merge", "replace"}:
        raise ValueError("mode must be merge or replace")

    rows = _read_csv_rows(csv_path)
    ids = [row.scryfall_id for row in rows]
    if ids:
        asyncio.run(_hydrate_cards(scryfall_client, cards_repo, ids))

    if mode == "replace":
        collection_repo.replace_all()

    collection_repo.bulk_upsert(rows, merge=(mode == "merge"))
    return ImportResult(rows_processed=len(rows), unique_cards=len(set(ids)))
