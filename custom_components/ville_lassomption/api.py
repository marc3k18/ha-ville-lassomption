"""Lecture de l'avis du pop-up de la page d'accueil de la Ville."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import time

import aiohttp

from .const import (
    BASE_URL,
    POPUP_URL,
    RAW_MAX_LENGTH,
    REQUEST_TIMEOUT,
    RESULT_BAD_ANSWER,
    RESULT_HTTP_ERROR,
    RESULT_NO_NOTICE,
    RESULT_OK,
    RESULT_UNREACHABLE,
)
from .parser import Notice, parse_response


@dataclass(frozen=True)
class Reading:
    """Une lecture du site : l'avis et comment elle s'est passée."""

    result: str
    notice: Notice | None = None
    http_status: int | None = None
    duration_ms: int | None = None
    error: str | None = None
    raw: str | None = None


class VilleLAssomptionError(Exception):
    """Le site de la Ville n'a pas pu être lu."""

    def __init__(self, reading: Reading) -> None:
        """Garde la lecture ratée pour le diagnostic."""
        super().__init__(reading.error)
        self.reading = reading


class VilleLAssomptionClient:
    """Client du site web public de la Ville de L'Assomption."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Prépare le client."""
        self._session = session

    async def async_read(self) -> Reading:
        """Lit le site. Lève VilleLAssomptionError, avec la lecture ratée, en cas d'échec."""
        start = time.monotonic()
        status: int | None = None

        def elapsed() -> int:
            return round((time.monotonic() - start) * 1000)

        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                response = await self._session.post(
                    POPUP_URL,
                    data={"action": "modal_popup", "lang": "fr"},
                    headers={"X-Requested-With": "XMLHttpRequest", "Referer": BASE_URL},
                )
                status = response.status
                if status >= 400:
                    raise VilleLAssomptionError(
                        Reading(RESULT_HTTP_ERROR, None, status, elapsed(), f"Code HTTP {status}")
                    )
                body = await response.text(encoding="utf-8")
        except (TimeoutError, aiohttp.ClientError) as err:
            message = "Délai dépassé" if isinstance(err, TimeoutError) else str(err) or type(err).__name__
            raise VilleLAssomptionError(
                Reading(RESULT_UNREACHABLE, None, status, elapsed(), message)
            ) from err

        raw = body[:RAW_MAX_LENGTH]
        try:
            notice = parse_response(body)
        except ValueError as err:
            raise VilleLAssomptionError(
                Reading(RESULT_BAD_ANSWER, None, status, elapsed(), str(err), raw)
            ) from err
        result = RESULT_OK if notice is not None else RESULT_NO_NOTICE
        return Reading(result, notice, status, elapsed(), None, raw)

    async def async_get_notice(self) -> Notice | None:
        """Retourne l'avis de la page d'accueil, ou None s'il n'y en a pas."""
        return (await self.async_read()).notice
