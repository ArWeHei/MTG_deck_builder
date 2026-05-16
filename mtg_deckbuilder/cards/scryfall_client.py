"""Scryfall API client wrappers used by import and build workflows."""

import asyncio
from collections.abc import Iterable
from typing import Any

import httpx
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential


class ScryfallClient:
    """Async wrapper for Scryfall endpoints used by the deck builder.

    The client applies retry logic and a small inter-request delay so collection
    imports can be resilient while remaining friendly to API limits.
    """

    def __init__(self, base_url: str, user_agent: str = "mtg-deckbuilder/0.1") -> None:
        """Create a Scryfall client.

        Args:
            base_url: Base Scryfall API URL, for example "https://api.scryfall.com".
            user_agent: User-Agent header value sent on all requests.
        """
        self.base_url = base_url.rstrip("/")
        self.user_agent = user_agent

    @retry(
        retry=retry_if_exception_type(httpx.HTTPError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.2, min=0.2, max=2),
        reraise=True,
    )
    async def get_card_by_id(self, scryfall_id: str) -> dict[str, Any]:
        """Fetch a single card by its Scryfall UUID.

        Args:
            scryfall_id: Card UUID as returned by Scryfall.

        Returns:
            Parsed JSON object for the requested card.

        Raises:
            httpx.HTTPError: Propagated after retry attempts are exhausted.
        """
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{self.base_url}/cards/{scryfall_id}",
                headers={"User-Agent": self.user_agent},
            )
            resp.raise_for_status()
            await asyncio.sleep(0.06)
            return resp.json()

    @retry(
        retry=retry_if_exception_type(httpx.HTTPError),
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=0.2, min=0.2, max=2),
        reraise=True,
    )
    async def get_cards_collection(self, ids: Iterable[str]) -> list[dict[str, Any]]:
        """Fetch many cards in a single Scryfall collection request.

        Args:
            ids: Iterable of Scryfall UUID strings.

        Returns:
            List of card JSON objects from the response `data` field.

        Raises:
            httpx.HTTPError: Propagated after retry attempts are exhausted.
        """
        identifiers = [{"id": cid} for cid in ids]
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                f"{self.base_url}/cards/collection",
                headers={"User-Agent": self.user_agent},
                json={"identifiers": identifiers},
            )
            resp.raise_for_status()
            await asyncio.sleep(0.06)
            payload = resp.json()
            return payload.get("data", [])
