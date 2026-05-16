"""Card model definitions."""

from pydantic import BaseModel, Field


class Card(BaseModel):
    """Normalized Scryfall card record used across storage and graph logic."""

    scryfall_id: str
    name: str
    mana_cost: str | None = None
    cmc: float | None = None
    type_line: str | None = None
    oracle_text: str | None = None
    color_identity: list[str] = Field(default_factory=list)
    legal_commander: bool = True
    raw: dict = Field(default_factory=dict)
