"""Typed state contract shared by all graph nodes."""

from typing import TypedDict


class DeckBuildState(TypedDict):
    """State payload passed through the deck-building graph."""

    user_prompt: str
    commander_ids: list[str]
    color_identity: list[str]
    pool_ids: list[str]
    selected_ids: list[str]
    validation_errors: list[str]
    role_quotas: dict[str, int]
    card_reasoning: dict[str, str]
    strategies: list[dict[str, object]]
    selected_strategy: dict[str, object] | None
