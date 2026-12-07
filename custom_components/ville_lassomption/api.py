"""Lecture de l'avis du pop-up de la page d'accueil de la Ville."""

from __future__ import annotations

import asyncio

import aiohttp

from .const import BASE_URL, POPUP_URL, REQUEST_TIMEOUT
from .parser import Notice, parse_response


class VilleLAssomptionError(Exception):
    """Le site de la Ville n'a pas pu être lu."""


class VilleLAssomptionClient:
    """Client du site web public de la Ville de L'Assomption."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Prépare le client."""
        self._session = session

    async def async_get_notice(self) -> Notice | None:
        """Retourne l'avis de la page d'accueil, ou None s'il n'y en a pas."""
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                response = await self._session.post(
                    POPUP_URL,
                    data={"action": "modal_popup", "lang": "fr"},
                    headers={"X-Requested-With": "XMLHttpRequest", "Referer": BASE_URL},
                )
                response.raise_for_status()
                body = await response.text(encoding="utf-8")
        except (TimeoutError, aiohttp.ClientError) as err:
            raise VilleLAssomptionError(f"Le site de la Ville ne répond pas : {err}") from err
        try:
            return parse_response(body)
        except ValueError as err:
            raise VilleLAssomptionError(f"Réponse inattendue du site de la Ville : {err}") from err
