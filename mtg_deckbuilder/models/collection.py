"""Collection model definitions."""

from pydantic import BaseModel


class CollectionItem(BaseModel):
    """Single owned-card row imported from collection sources.

    Note:
        Consider using pandas for managing and preprocessing collection data
        in the future, especially for large datasets or complex transformations.
    """

    scryfall_id: str
    quantity: int = 1
    foil: bool = False
    condition: str | None = None
    language: str | None = None
    purchase_price: float | None = None
    manabox_id: str | None = None
