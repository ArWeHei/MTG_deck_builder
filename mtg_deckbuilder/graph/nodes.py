"""Graph node implementations for deck construction."""

import json
import sqlite3

from mtg_deckbuilder.graph.state import DeckBuildState
from mtg_deckbuilder.storage.cards_repo import CardsRepo
from mtg_deckbuilder.storage.collection_repo import CollectionRepo


def load_commander_node(state: DeckBuildState, conn: sqlite3.Connection) -> DeckBuildState:
    """Validate commanders and derive color identity for the build state.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.

    Returns:
        DeckBuildState: Updated state with color identity and validation errors.
    """

    cards_repo = CardsRepo(conn)
    collection_repo = CollectionRepo(conn)
    commander_ids = state.get("commander_ids", [])
    if not commander_ids:
        return {**state, "validation_errors": ["At least one commander is required"]}

    color_identity: set[str] = set()
    errors: list[str] = []
    for cid in commander_ids:
        card = cards_repo.get_card(cid)
        if card is None:
            errors.append(f"Commander not found in cache: {cid}")
            continue
        if collection_repo.count_owned(cid) <= 0:
            errors.append(f"Commander is not in your collection: {card['name']}")
        ci = set(json.loads(card["color_identity"]))
        color_identity |= ci
        is_legendary = "Legendary" in (card["type_line"] or "")
        is_commander_compatible = "can be your commander" in (card["oracle_text"] or "").lower()
        if not (is_legendary or is_commander_compatible):
            errors.append(f"Commander is not commander-eligible: {card['name']}")
    return {**state, "color_identity": sorted(color_identity), "validation_errors": errors}


def build_pool_node(state: DeckBuildState, conn: sqlite3.Connection) -> DeckBuildState:
    """Build a legal, collection-owned candidate pool for the commander colors.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.

    Returns:
        DeckBuildState: Updated state with pool card ids.
    """

    repo = CollectionRepo(conn)
    colors = set(state.get("color_identity", []))
    exclude_ids = set(state.get("commander_ids", []))
    pool = repo.find_owned_pool_for_color_identity(colors, exclude_ids)
    pool_ids = [row["scryfall_id"] for row in pool]
    return {**state, "pool_ids": pool_ids}


def analyze_theme_node(state: DeckBuildState) -> DeckBuildState:
    """Populate default role quotas used by curation.

    Args:
        state: Current graph state.

    Returns:
        DeckBuildState: Updated state with role quotas.
    """

    quotas = {
        "ramp": 10,
        "draw": 10,
        "removal": 10,
        "board_wipe": 3,
        "lands": 37,
    }
    return {**state, "role_quotas": quotas}


def curate_deck_node(state: DeckBuildState, conn: sqlite3.Connection) -> DeckBuildState:
    """Select non-land spells from the candidate pool.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.

    Returns:
        DeckBuildState: Updated state with selected non-commander card ids.
    """

    cards_repo = CardsRepo(conn)
    commander_count = len(state.get("commander_ids", []))
    target_non_commander = max(0, 100 - commander_count)

    pool_rows = cards_repo.get_cards_by_ids(state.get("pool_ids", []))
    non_lands = [row for row in pool_rows if "Land" not in (row["type_line"] or "")]
    non_lands_sorted = sorted(non_lands, key=lambda r: (r["cmc"] is None, r["cmc"] or 0, r["name"]))
    target_spells = max(0, target_non_commander - 37)
    selected = [row["scryfall_id"] for row in non_lands_sorted[:target_spells]]
    return {**state, "selected_ids": selected}


def build_mana_base_node(state: DeckBuildState, conn: sqlite3.Connection) -> DeckBuildState:
    """Add lands and filler cards to reach the target deck size.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.

    Returns:
        DeckBuildState: Updated state with a complete non-commander selection.
    """

    cards_repo = CardsRepo(conn)
    commander_count = len(state.get("commander_ids", []))
    target_non_commander = max(0, 100 - commander_count)
    target_lands = min(37, target_non_commander)

    already_selected = list(state.get("selected_ids", []))
    pool_rows = cards_repo.get_cards_by_ids(state.get("pool_ids", []))
    pool_lookup = {str(row["scryfall_id"]): row for row in pool_rows}
    selected_set = set(already_selected)

    land_candidates = [
        row
        for row in pool_rows
        if "Land" in (row["type_line"] or "") and str(row["scryfall_id"]) not in selected_set
    ]
    land_candidates_sorted = sorted(land_candidates, key=lambda r: r["name"])

    lands_to_add = max(0, target_lands)
    selected_with_lands = already_selected + [
        str(row["scryfall_id"]) for row in land_candidates_sorted[:lands_to_add]
    ]

    final_target = max(0, target_non_commander)
    if len(selected_with_lands) < final_target:
        fillers = [
            sid
            for sid in state.get("pool_ids", [])
            if sid not in set(selected_with_lands) and sid in pool_lookup
        ]
        selected_with_lands.extend(fillers[: final_target - len(selected_with_lands)])
    else:
        selected_with_lands = selected_with_lands[:final_target]

    return {**state, "selected_ids": selected_with_lands}


def validate_deck_node(state: DeckBuildState, conn: sqlite3.Connection) -> DeckBuildState:
    """Run final deck validation checks.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.

    Returns:
        DeckBuildState: Updated state containing accumulated validation errors.
    """

    cards_repo = CardsRepo(conn)
    errors = list(state.get("validation_errors", []))
    commander_ids = state.get("commander_ids", [])
    selected_ids = state.get("selected_ids", [])
    total = len(commander_ids) + len(selected_ids)
    if total != 100:
        errors.append(f"Deck must have 100 cards total, got {total}")

    if len(selected_ids) != len(set(selected_ids)):
        errors.append("Deck has duplicates in non-commander cards")

    allowed_colors = set(state.get("color_identity", []))
    for sid in selected_ids:
        row = cards_repo.get_card(sid)
        if row is None:
            errors.append(f"Missing card in cache: {sid}")
            continue
        row_ci = set(json.loads(row["color_identity"]))
        if not row_ci.issubset(allowed_colors):
            errors.append(f"Color identity violation: {row['name']}")
    return {**state, "validation_errors": errors}
