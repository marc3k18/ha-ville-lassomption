"""Lecture du site public de la Ville et de ses cartes ArcGIS."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, tzinfo
import json
import time
from typing import Any

import aiohttp

from .city import (
    ALERT_FIELDS,
    Alert,
    Beach,
    CityEvent,
    NewsItem,
    Rink,
    parse_alerts,
    parse_beach,
    parse_calendar,
    parse_news,
    parse_rinks,
    parse_taxes,
    sector_found,
)
from .const import (
    ALERT_ZONES_URL,
    ALERTS_URL,
    BASE_URL,
    BEACH_DATA_URL,
    CALENDAR_MAX_MONTHS,
    CALENDAR_URL,
    NEWS_URL,
    POPUP_URL,
    RAW_MAX_LENGTH,
    REQUEST_TIMEOUT,
    RESULT_BAD_ANSWER,
    RESULT_HTTP_ERROR,
    RESULT_NO_NOTICE,
    RESULT_OK,
    RESULT_UNREACHABLE,
    RINK_LAYERS,
    RINKS_URL,
    SECTOR_LAYERS,
    SECTORS_URL,
    TAXES_URL,
)
from .parser import Notice, parse_response


@dataclass(frozen=True)
class Reading:
    """Une lecture d'une source : le résultat et comment elle s'est passée."""

    result: str
    notice: Notice | None = None
    http_status: int | None = None
    duration_ms: int | None = None
    error: str | None = None
    raw: str | None = None


@dataclass(frozen=True)
class CalendarData:
    """Les événements publiés du calendrier de la Ville."""

    events: tuple[CityEvent, ...]
    first_month: date
    last_month: date


class VilleLAssomptionError(Exception):
    """Une source n'a pas pu être lue."""

    def __init__(self, reading: Reading) -> None:
        """Garde la lecture ratée pour le diagnostic."""
        super().__init__(reading.error)
        self.reading = reading


class _Timer:
    """Durée totale des requêtes d'une lecture."""

    def __init__(self) -> None:
        self.start = time.monotonic()
        self.status: int | None = None

    @property
    def elapsed(self) -> int:
        return round((time.monotonic() - self.start) * 1000)

    def reading(self, result: str, error: str | None = None, raw: str | None = None) -> Reading:
        return Reading(result, None, self.status, self.elapsed, error, raw)

    def bad_answer(self, err: Exception, raw: str | None = None) -> VilleLAssomptionError:
        return VilleLAssomptionError(self.reading(RESULT_BAD_ANSWER, str(err), raw))


def _add_months(day: date, months: int) -> date:
    """Premier jour du mois, « months » mois plus tard (ou plus tôt)."""
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


class VilleLAssomptionClient:
    """Client du site web public de la Ville de L'Assomption."""

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Prépare le client."""
        self._session = session

    async def _fetch(
        self,
        timer: _Timer,
        url: str,
        *,
        method: str = "GET",
        params: dict[str, str] | None = None,
        data: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
    ) -> str:
        """Une requête. Lève VilleLAssomptionError en cas d'échec."""
        try:
            async with asyncio.timeout(REQUEST_TIMEOUT):
                response = await self._session.request(method, url, params=params, data=data, headers=headers)
                timer.status = response.status
                if response.status >= 400:
                    raise VilleLAssomptionError(
                        timer.reading(RESULT_HTTP_ERROR, f"Code HTTP {response.status}")
                    )
                return await response.text(encoding="utf-8")
        except (TimeoutError, aiohttp.ClientError) as err:
            message = "Délai dépassé" if isinstance(err, TimeoutError) else str(err) or type(err).__name__
            raise VilleLAssomptionError(timer.reading(RESULT_UNREACHABLE, message)) from err

    async def _fetch_json(self, timer: _Timer, url: str, params: dict[str, str]) -> Any:
        """Une requête ArcGIS (JSON)."""
        body = await self._fetch(timer, url, params={**params, "f": "json"})
        try:
            return json.loads(body)
        except ValueError as err:
            raise timer.bad_answer(err, body[:RAW_MAX_LENGTH]) from err

    async def async_read(self) -> Reading:
        """Lit l'avis de la page d'accueil. Lève VilleLAssomptionError en cas d'échec."""
        timer = _Timer()
        body = await self._fetch(
            timer,
            POPUP_URL,
            method="POST",
            data={"action": "modal_popup", "lang": "fr"},
            headers={"X-Requested-With": "XMLHttpRequest", "Referer": BASE_URL},
        )
        raw = body[:RAW_MAX_LENGTH]
        try:
            notice = parse_response(body)
        except ValueError as err:
            raise timer.bad_answer(err, raw) from err
        result = RESULT_OK if notice is not None else RESULT_NO_NOTICE
        return Reading(result, notice, timer.status, timer.elapsed, None, raw)

    async def async_get_notice(self) -> Notice | None:
        """Retourne l'avis de la page d'accueil, ou None s'il n'y en a pas."""
        return (await self.async_read()).notice

    async def async_read_calendar(self, today: date) -> tuple[CalendarData, Reading]:
        """Lit le calendrier du mois passé jusqu'au premier mois sans événement."""
        timer = _Timer()
        first = _add_months(today, -1)
        events: list[CityEvent] = []
        last = first
        for offset in range(CALENDAR_MAX_MONTHS):
            month = _add_months(first, offset)
            body = await self._fetch(timer, CALENDAR_URL.format(month=month.month, year=month.year))
            try:
                found = parse_calendar(body, month.year, month.month)
            except ValueError as err:
                raise timer.bad_answer(err, body[:RAW_MAX_LENGTH]) from err
            # Le mois passé et le mois en cours peuvent être vides; après, un mois vide n'est pas publié.
            if not found and offset > 1:
                break
            events.extend(found)
            last = month
        events.sort(key=lambda event: event.day)
        return CalendarData(tuple(events), first, last), timer.reading(RESULT_OK)

    async def async_read_news(self) -> tuple[NewsItem, Reading]:
        """Lit la dernière nouvelle."""
        timer = _Timer()
        body = await self._fetch(timer, NEWS_URL)
        try:
            item = parse_news(body, BASE_URL)
        except ValueError as err:
            raise timer.bad_answer(err, body[:RAW_MAX_LENGTH]) from err
        return item, timer.reading(RESULT_OK)

    async def async_read_beach(self) -> tuple[Beach, Reading]:
        """Lit l'état de la plage du parc Léo-Jacques. Hors saison, rien n'est écrit : pas une erreur."""
        timer = _Timer()
        data = await self._fetch_json(timer, BEACH_DATA_URL, {})
        try:
            beach = parse_beach(data)
        except ValueError as err:
            raise timer.bad_answer(err, json.dumps(data)[:RAW_MAX_LENGTH]) from err
        return beach, timer.reading(RESULT_OK if beach.published else RESULT_NO_NOTICE)

    async def async_read_taxes(self) -> tuple[list[CityEvent], Reading]:
        """Lit les échéances des taxes municipales."""
        timer = _Timer()
        body = await self._fetch(timer, TAXES_URL)
        try:
            events = parse_taxes(body, TAXES_URL)
        except ValueError as err:
            raise timer.bad_answer(err, body[:RAW_MAX_LENGTH]) from err
        return events, timer.reading(RESULT_OK)

    async def async_read_alerts(
        self, home: tuple[float, float] | None, tz: tzinfo
    ) -> tuple[list[Alert], Reading]:
        """Lit les fiches de la carte Info-Travaux et les zones touchées."""
        timer = _Timer()
        points = await self._fetch_json(
            timer,
            ALERTS_URL,
            {
                "where": "1=1",
                "outFields": ",".join(ALERT_FIELDS),
                "returnGeometry": "true",
                "outSR": "4326",
            },
        )
        zones = await self._fetch_json(
            timer,
            ALERT_ZONES_URL,
            {"where": "1=1", "outFields": "parentglobalid", "returnGeometry": "true", "outSR": "4326"},
        )
        try:
            alerts = parse_alerts(points, zones, home, tz)
        except ValueError as err:
            raise timer.bad_answer(err) from err
        return alerts, timer.reading(RESULT_OK)

    async def async_read_rinks(self) -> tuple[list[Rink], Reading]:
        """Lit l'état des patinoires extérieures."""
        timer = _Timer()
        layers = {
            layer: await self._fetch_json(
                timer,
                RINKS_URL.format(layer=layer),
                {"where": "1=1", "outFields": "*", "returnGeometry": "false"},
            )
            for layer in RINK_LAYERS
        }
        try:
            rinks = parse_rinks(layers)
        except ValueError as err:
            raise timer.bad_answer(err) from err
        return rinks, timer.reading(RESULT_OK)

    async def async_find_sector(self, latitude: float, longitude: float) -> str | None:
        """Secteur de collecte (est ou ouest) où se trouve ce point, ou None."""
        timer = _Timer()
        for sector, layer in SECTOR_LAYERS.items():
            data = await self._fetch_json(
                timer,
                SECTORS_URL.format(layer=layer),
                {
                    "geometry": f"{longitude},{latitude}",
                    "geometryType": "esriGeometryPoint",
                    "inSR": "4326",
                    "spatialRel": "esriSpatialRelIntersects",
                    "outFields": "OBJECTID",
                    "returnGeometry": "false",
                },
            )
            try:
                if sector_found(data):
                    return sector
            except ValueError as err:
                raise timer.bad_answer(err) from err
        return None
