"""Deck result model definitions."""

from pydantic import BaseModel, Field


class DeckCard(BaseModel):
    """Card entry in a built deck list."""

    scryfall_id: str
    name: str
    quantity: int = 1
    role: str = "mainboard"
    reasoning: str | None = None


class DeckResult(BaseModel):
    """Structured output of one deck-building run."""

    name: str | None = None
    format: str = "commander"
    commander_ids: list[str] = Field(default_factory=list)
    cards: list[DeckCard] = Field(default_factory=list)
    validation_errors: list[str] = Field(default_factory=list)
