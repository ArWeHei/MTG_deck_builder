"""Graph node implementations for deck construction."""

import json
import logging
import sqlite3
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage

from mtg_deckbuilder.graph.state import DeckBuildState
from mtg_deckbuilder.graph.tools import QueryBudget, build_search_collection_tool
from mtg_deckbuilder.llm.prompts import (
    DECKBUILDING_CONTEXT_PROMPT,
    ITERATIVE_CURATE_SYSTEM_PROMPT,
    ITERATIVE_CURATE_TURN_PROMPT,
    STRATEGY_PROMPT,
)
from mtg_deckbuilder.storage.cards_repo import CardsRepo
from mtg_deckbuilder.storage.collection_repo import CollectionRepo


logger = logging.getLogger(__name__)

def _extract_llm_text(content: Any) -> str:
    """Normalize LangChain response content into plain text.

    Args:
        content: Response content returned by an LLM message.

    Returns:
        str: Flattened text content.
    """

    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(parts)
    return str(content)


def _debug_messages_payload(messages: list[Any]) -> list[dict[str, Any]]:
    """Build a compact, serializable representation of LLM messages.

    Args:
        messages: Message objects or raw payload values sent to the model.

    Returns:
        list[dict[str, Any]]: Message metadata for debug logging.
    """

    payload: list[dict[str, Any]] = []
    for message in messages:
        message_type = getattr(message, "type", message.__class__.__name__)
        message_content = getattr(message, "content", message)
        entry: dict[str, Any] = {
            "type": str(message_type),
            "content": _extract_llm_text(message_content),
        }
        tool_calls = getattr(message, "tool_calls", None)
        if tool_calls:
            entry["tool_calls"] = tool_calls
        payload.append(entry)
    return payload


def _strip_code_fences(text: str) -> str:
    """Remove surrounding markdown code fences when present.

    Args:
        text: Raw LLM response.

    Returns:
        str: Response with common code fence wrappers removed.
    """

    stripped = text.strip()
    if stripped.startswith("```") and stripped.endswith("```"):
        lines = stripped.splitlines()
        if len(lines) >= 2:
            return "\n".join(lines[1:-1]).strip()
    return stripped


def _normalize_strategy_payload(payload: Any) -> list[dict[str, object]]:
    """Validate and normalize strategy payload from LLM JSON output.

    Args:
        payload: Decoded JSON value from LLM response.

    Returns:
        list[dict[str, object]]: Normalized strategy payload.

    Raises:
        ValueError: If the payload does not match expected structure.
    """

    if not isinstance(payload, list) or len(payload) != 3:
        raise ValueError("Strategy response must be a list with exactly 3 items")

    normalized: list[dict[str, object]] = []
    required_quota_keys = {"ramp", "draw", "removal", "board_wipe", "threats", "lands"}
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("Each strategy must be an object")
        name = item.get("name")
        description = item.get("description")
        role_quotas = item.get("role_quotas")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Each strategy must include a non-empty name")
        if not isinstance(description, str) or not description.strip():
            raise ValueError("Each strategy must include a non-empty description")
        if not isinstance(role_quotas, dict):
            raise ValueError("Each strategy must include role_quotas")

        quotas: dict[str, int] = {}
        for key in required_quota_keys:
            value = role_quotas.get(key)
            if not isinstance(value, int):
                raise ValueError(f"Strategy role_quotas.{key} must be an integer")
            quotas[key] = value
        normalized.append({"name": name.strip(), "description": description.strip(), "role_quotas": quotas})

    return normalized


def load_commander_node(state: DeckBuildState, conn: sqlite3.Connection) -> DeckBuildState:
    """Validate commanders and derive color identity for the build state.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.

    Returns:
        DeckBuildState: Updated state with color identity and validation errors.
    """

    commander_ids = state.get("commander_ids", [])
    logger.info("Starting load_commander node with %d commander(s)", len(commander_ids))
    cards_repo = CardsRepo(conn)
    collection_repo = CollectionRepo(conn)
    if not commander_ids:
        logger.info("load_commander node failed validation: no commanders provided")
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
    logger.info(
        "Completed load_commander node: color_identity=%s, validation_errors=%d",
        sorted(color_identity),
        len(errors),
    )
    return {**state, "color_identity": sorted(color_identity), "validation_errors": errors}


def build_pool_node(state: DeckBuildState, conn: sqlite3.Connection) -> DeckBuildState:
    """Build a legal, collection-owned candidate pool for the commander colors.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.

    Returns:
        DeckBuildState: Updated state with pool card ids.
    """

    colors = set(state.get("color_identity", []))
    exclude_ids = set(state.get("commander_ids", []))
    logger.info(
        "Starting build_pool node for colors=%s excluding %d commander(s)",
        sorted(colors),
        len(exclude_ids),
    )
    repo = CollectionRepo(conn)
    pool = repo.find_owned_pool_for_color_identity(colors, exclude_ids)
    pool_ids = [row["scryfall_id"] for row in pool]
    logger.info("Completed build_pool node with %d pool card(s)", len(pool_ids))
    return {**state, "pool_ids": pool_ids}


def propose_strategies_node(
    state: DeckBuildState, conn: sqlite3.Connection, llm: BaseChatModel
) -> DeckBuildState:
    """Generate candidate deck strategies for the selected commanders.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.
        llm: Configured chat model.

    Returns:
        DeckBuildState: Updated state including strategy options or a validation error.
    """

    commander_ids = state.get("commander_ids", [])
    logger.info("Starting propose_strategies node for %d commander(s)", len(commander_ids))
    rows = CardsRepo(conn).get_cards_by_ids(commander_ids)
    rows_by_id = {str(row["scryfall_id"]): row for row in rows}
    commander_lines: list[str] = []
    for cid in commander_ids:
        row = rows_by_id.get(cid)
        if row is None:
            commander_lines.append(f"- {cid}: (missing from local cache)")
            continue
        commander_lines.append(
            "- "
            f"{row['name']} | Type: {row['type_line'] or ''} | "
            f"Oracle: {row['oracle_text'] or ''}"
        )

    user_context = (
        "Commander Information:\n"
        f"{chr(10).join(commander_lines)}\n\n"
        f"Color identity: {', '.join(state.get('color_identity', [])) or 'colorless'}\n"
        f"User guidance: {state.get('user_prompt', '').strip() or 'None'}"
    )

    errors = list(state.get("validation_errors", []))
    llm_messages = [
        SystemMessage(content=DECKBUILDING_CONTEXT_PROMPT),
        SystemMessage(content=STRATEGY_PROMPT),
        HumanMessage(content=user_context),
    ]
    logger.debug(
        "LLM query for strategy proposals: %s",
        json.dumps(_debug_messages_payload(llm_messages), ensure_ascii=True),
    )
    try:
        response = llm.invoke(llm_messages)
        logger.debug(
            "LLM response for strategy proposals: %s",
            _extract_llm_text(response.content),
        )
        text = _strip_code_fences(_extract_llm_text(response.content))
        parsed = json.loads(text)
        strategies = _normalize_strategy_payload(parsed)
        logger.info("Completed propose_strategies node with %d strategy option(s)", len(strategies))
        return {**state, "strategies": strategies}
    except (json.JSONDecodeError, ValueError) as exc:
        errors.append(f"Could not parse strategy proposals: {exc}")
        logger.info("Strategy proposal parsing failed: %s", exc)
    except Exception as exc:  # pragma: no cover - provider/runtime specific failures
        errors.append(f"Could not generate strategy proposals: {exc}")
        logger.info("Strategy proposal generation failed: %s", exc)
    logger.info("Completed propose_strategies node with 0 strategy option(s)")
    return {**state, "strategies": [], "validation_errors": errors}


def analyze_theme_node(state: DeckBuildState) -> DeckBuildState:
    """Populate default role quotas used by curation.

    Args:
        state: Current graph state.

    Returns:
        DeckBuildState: Updated state with role quotas.
    """

    logger.info("Starting analyze_theme node")
    quotas = {
        "ramp": 10,
        "draw": 10,
        "removal": 10,
        "board_wipe": 3,
        "threats": 30,
        "lands": 37,
    }

    selected_strategy = state.get("selected_strategy")
    if isinstance(selected_strategy, dict):
        strategy_quotas = selected_strategy.get("role_quotas")
        if isinstance(strategy_quotas, dict):
            for key, value in strategy_quotas.items():
                if key in quotas and isinstance(value, int):
                    quotas[key] = value
    logger.info("Completed analyze_theme node with role_quotas=%s", quotas)
    return {**state, "role_quotas": quotas, "card_reasoning": state.get("card_reasoning", {})}


def _classify_card_roles(card_row: sqlite3.Row) -> set[str]:
    """Approximate role tags for a card from type and oracle text.

    Args:
        card_row: Card row from SQLite.

    Returns:
        set[str]: Role labels inferred for the card.
    """

    roles: set[str] = set()
    type_line = (card_row["type_line"] or "").lower()
    oracle = (card_row["oracle_text"] or "").lower()

    if "land" in type_line:
        roles.add("lands")
        return roles

    if "draw" in oracle:
        roles.add("draw")
    if "counter target" in oracle or "destroy target" in oracle or "exile target" in oracle:
        roles.add("removal")
    if (
        (("destroy all" in oracle or "exile all" in oracle) and "creature" in oracle)
        or ("each creature" in oracle and ("destroy" in oracle or "exile" in oracle))
    ):
        roles.add("board_wipe")
    if (
        ("add " in oracle and "mana" in oracle)
        or ("search your library" in oracle and "land" in oracle)
    ):
        roles.add("ramp")
    if "creature" in type_line or "planeswalker" in type_line:
        roles.add("threats")

    return roles


def _build_role_counts(selected_ids: list[str], lookup: dict[str, sqlite3.Row]) -> dict[str, int]:
    """Compute approximate role counts for selected non-land spells.

    Args:
        selected_ids: Selected non-land card ids.
        lookup: Card lookup map by id.

    Returns:
        dict[str, int]: Current role counts.
    """

    counts = {"ramp": 0, "draw": 0, "removal": 0, "board_wipe": 0, "threats": 0}
    for sid in selected_ids:
        row = lookup.get(sid)
        if row is None:
            continue
        for role in _classify_card_roles(row):
            if role in counts:
                counts[role] += 1
    return counts


def _build_gap_analysis(role_quotas: dict[str, int], role_counts: dict[str, int]) -> str:
    """Produce concise guidance on what card roles are still missing.

    Args:
        role_quotas: Target role quotas.
        role_counts: Current role counts.

    Returns:
        str: Human-readable gap summary.
    """

    gaps: list[str] = []
    for role in ("ramp", "draw", "removal", "board_wipe", "threats"):
        quota = int(role_quotas.get(role, 0))
        have = int(role_counts.get(role, 0))
        missing = max(0, quota - have)
        if missing > 0:
            gaps.append(f"{role}: missing {missing} (have {have}/{quota})")
    if not gaps:
        return "Core quotas are currently met; prioritize synergy and mana-curve quality."
    return "; ".join(gaps)


def _normalize_iterative_picks(payload: Any) -> list[dict[str, str]]:
    """Validate and normalize iterative card-pick payload.

    Args:
        payload: Decoded JSON object from the model.

    Returns:
        list[dict[str, str]]: Normalized picks with card id and reasoning.

    Raises:
        ValueError: If payload structure is invalid.
    """

    if isinstance(payload, dict):
        payload = payload.get("picks", [])
    if not isinstance(payload, list):
        raise ValueError("Iterative picks must be an array or object with picks array")

    normalized: list[dict[str, str]] = []
    for item in payload[:10]:
        if not isinstance(item, dict):
            continue
        sid = item.get("scryfall_id")
        reasoning = item.get("reasoning")
        if not isinstance(sid, str) or not sid.strip():
            continue
        if not isinstance(reasoning, str) or not reasoning.strip():
            continue
        normalized.append({"scryfall_id": sid.strip(), "reasoning": reasoning.strip()})
    return normalized


def _invoke_iterative_turn(
    *,
    llm: BaseChatModel,
    search_tool: Any,
    turn_prompt: str,
) -> list[dict[str, str]]:
    """Execute one iterative curation turn using tool-calling.

    Args:
        llm: Configured chat model.
        search_tool: Bound search_collection tool.
        turn_prompt: Turn-specific prompt payload.

    Returns:
        list[dict[str, str]]: Proposed picks for this iteration.

    Raises:
        ValueError: If the LLM response cannot be parsed.
    """

    llm_with_tools = llm.bind_tools([search_tool])
    messages: list[Any] = [
        SystemMessage(content=ITERATIVE_CURATE_SYSTEM_PROMPT),
        HumanMessage(content=turn_prompt),
    ]
    logger.debug(
        "LLM query for iterative curation turn: %s",
        json.dumps(_debug_messages_payload(messages), ensure_ascii=True),
    )
    for _ in range(max_iterative_turns):
        response = llm_with_tools.invoke(messages)
        logger.debug("LLM response for iterative curation turn: %s", _extract_llm_text(response.content))
        messages.append(response)

        tool_calls = getattr(response, "tool_calls", [])
        if tool_calls:
            logger.info("Iterative curation turn requested %d tool call(s)", len(tool_calls))
            for tool_call in tool_calls:
                tool_result = search_tool.invoke(tool_call.get("args", {}))
                logger.debug(
                    "Tool response for search_collection call id=%s: %s",
                    str(tool_call.get("id", "")),
                    json.dumps(tool_result, ensure_ascii=True),
                )
                messages.append(
                    ToolMessage(
                        content=json.dumps(tool_result),
                        tool_call_id=str(tool_call.get("id", "")),
                    )
                )
            logger.debug(
                "LLM query for iterative curation follow-up: %s",
                json.dumps(_debug_messages_payload(messages), ensure_ascii=True),
            )
            continue

        content = _strip_code_fences(_extract_llm_text(response.content))
        parsed = json.loads(content)
        return _normalize_iterative_picks(parsed)

    raise ValueError("Iterative curation did not finish within max response turns")


def _fallback_curate(
    *,
    target_spells: int,
    pool_rows: list[sqlite3.Row],
) -> list[str]:
    """Fallback spell selection when LLM curation is unavailable.

    Args:
        target_spells: Number of non-land spells to select.
        pool_rows: Full candidate pool rows.

    Returns:
        list[str]: Selected spell ids.
    """

    non_lands = [row for row in pool_rows if "Land" not in (row["type_line"] or "")]
    non_lands_sorted = sorted(non_lands, key=lambda r: (r["cmc"] is None, r["cmc"] or 0, r["name"]))
    return [str(row["scryfall_id"]) for row in non_lands_sorted[:target_spells]]


def iterative_curate_node(
    state: DeckBuildState,
    conn: sqlite3.Connection,
    llm: BaseChatModel | None = None,
) -> DeckBuildState:
    """Iteratively select non-land spells using bounded collection queries.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.
        llm: Optional configured chat model for iterative curation.

    Returns:
        DeckBuildState: Updated state with selected card ids and reasoning.
    """

    commander_ids = state.get("commander_ids", [])
    commander_count = len(commander_ids)
    logger.info(
        "Starting iterative_curate node with %d commander(s) and %d pool candidate(s)",
        commander_count,
        len(state.get("pool_ids", [])),
    )
    cards_repo = CardsRepo(conn)
    collection_repo = CollectionRepo(conn)

    role_quotas = state.get("role_quotas", {})
    lands_quota = int(role_quotas.get("lands", 37))
    target_non_commander = max(0, 100 - commander_count)
    target_spells = max(0, target_non_commander - lands_quota)

    pool_ids = state.get("pool_ids", [])
    pool_rows = cards_repo.get_cards_by_ids(pool_ids)
    pool_lookup = {str(row["scryfall_id"]): row for row in pool_rows}
    valid_non_land_ids = {
        str(row["scryfall_id"])
        for row in pool_rows
        if "land" not in (row["type_line"] or "").lower()
    }

    if llm is None:
        fallback_selected = _fallback_curate(target_spells=target_spells, pool_rows=pool_rows)
        logger.info(
            "LLM unavailable; using fallback curation and selecting %d spell(s)",
            len(fallback_selected),
        )
        return {
            **state,
            "selected_ids": fallback_selected,
            "card_reasoning": state.get("card_reasoning", {}),
        }

    selected: list[str] = []
    selected_set: set[str] = set()
    card_reasoning = dict(state.get("card_reasoning", {}))
    errors = list(state.get("validation_errors", []))
    max_iterations = 12

    for iteration in range(1, max_iterations + 1):
        if len(selected) >= target_spells:
            break

        logger.info(
            "Iterative curation iteration %d/%d (selected %d/%d)",
            iteration,
            max_iterations,
            len(selected),
            target_spells,
        )

        role_counts = _build_role_counts(selected, pool_lookup)
        gap_analysis = _build_gap_analysis(role_quotas, role_counts)

        exclusion_set = set(commander_ids) | selected_set
        budget = QueryBudget(max_queries=5, max_seen_cards=32)
        search_tool = build_search_collection_tool(
            repo=collection_repo,
            color_identity=set(state.get("color_identity", [])),
            exclude_ids=exclusion_set,
            budget=budget,
        )

        selected_names = [
            str(pool_lookup[sid]["name"])
            for sid in selected
            if sid in pool_lookup
        ]
        selected_strategy = state.get("selected_strategy")
        strategy_text = "none"
        if isinstance(selected_strategy, dict):
            strategy_text = (
                f"{selected_strategy.get('name', '')}: "
                f"{selected_strategy.get('description', '')}"
            ).strip(": ")

        turn_prompt = ITERATIVE_CURATE_TURN_PROMPT.format(
            iteration=iteration,
            commander_ids=", ".join(commander_ids),
            color_identity=", ".join(state.get("color_identity", [])) or "colorless",
            user_prompt=state.get("user_prompt", "") or "none",
            selected_strategy=strategy_text,
            role_quotas=json.dumps(role_quotas, sort_keys=True),
            role_counts=json.dumps(role_counts, sort_keys=True),
            gap_analysis=gap_analysis,
            selected_non_lands=", ".join(selected_names) if selected_names else "none",
        )

        try:
            picks = _invoke_iterative_turn(llm=llm, search_tool=search_tool, turn_prompt=turn_prompt)
        except Exception as exc:  # pragma: no cover - provider/runtime specific failures
            errors.append(f"Iterative curation failed on iteration {iteration}: {exc}")
            logger.info("Iterative curation iteration %d failed: %s", iteration, exc)
            break

        if not picks:
            errors.append(f"Iterative curation returned no picks on iteration {iteration}")
            logger.info("Iterative curation iteration %d returned no picks", iteration)
            break

        for pick in picks:
            sid = pick["scryfall_id"]
            if sid in selected_set:
                continue
            if sid not in valid_non_land_ids:
                errors.append(f"Iterative curation proposed invalid card id: {sid}")
                continue
            selected.append(sid)
            selected_set.add(sid)
            card_reasoning[sid] = pick["reasoning"]
            if len(selected) >= target_spells:
                break

        logger.info(
            "Completed iteration %d with %d total selected spell(s)",
            iteration,
            len(selected),
        )

    if len(selected) < target_spells:
        errors.append(
            "Iterative curation stopped before filling non-land quota "
            f"({len(selected)}/{target_spells}); manual retry recommended"
        )
        logger.info(
            "Iterative curation ended early with %d/%d selected spell(s)",
            len(selected),
            target_spells,
        )

    logger.info(
        "Completed iterative_curate node with %d selected spell(s) and %d validation error(s)",
        len(selected[:target_spells]),
        len(errors),
    )

    return {
        **state,
        "selected_ids": selected[:target_spells],
        "card_reasoning": card_reasoning,
        "validation_errors": errors,
    }


def curate_deck_node(state: DeckBuildState, conn: sqlite3.Connection) -> DeckBuildState:
    """Backward-compatible wrapper for iterative curation.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.

    Returns:
        DeckBuildState: Updated state with selected non-commander card ids.
    """

    return iterative_curate_node(state=state, conn=conn, llm=None)


def build_mana_base_node(state: DeckBuildState, conn: sqlite3.Connection) -> DeckBuildState:
    """Add lands and filler cards to reach the target deck size.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.

    Returns:
        DeckBuildState: Updated state with a complete non-commander selection.
    """

    logger.info("Starting build_mana_base node")
    cards_repo = CardsRepo(conn)
    commander_count = len(state.get("commander_ids", []))
    target_non_commander = max(0, 100 - commander_count)
    lands_quota = int(state.get("role_quotas", {}).get("lands", 37))
    target_lands = min(lands_quota, target_non_commander)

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

    logger.info(
        "Completed build_mana_base node with %d non-commander card(s)",
        len(selected_with_lands),
    )
    return {**state, "selected_ids": selected_with_lands}


def validate_deck_node(state: DeckBuildState, conn: sqlite3.Connection) -> DeckBuildState:
    """Run final deck validation checks.

    Args:
        state: Current graph state.
        conn: Open SQLite connection.

    Returns:
        DeckBuildState: Updated state containing accumulated validation errors.
    """

    logger.info("Starting validate_deck node")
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
    logger.info(
        "Completed validate_deck node with %d validation error(s)",
        len(errors),
    )
    return {**state, "validation_errors": errors}
