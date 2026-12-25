"""Lecture du site public de la Ville et de ses cartes ArcGIS."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from datetime import date, datetime, tzinfo
import json
import re
import time
from typing import Any

import aiohttp
from homeassistant.util import dt as dt_util

from .cache import ResponseCache, cache_key
from .city import (
    ALERT_FIELDS,
    Alert,
    Assessment,
    Beach,
    CityEvent,
    Council,
    EcoparcHours,
    FloodZone,
    NewsItem,
    Property,
    PublicNotice,
    Rink,
    WinterLot,
    parse_agendas,
    parse_alerts,
    parse_assessment,
    parse_beach,
    parse_calendar,
    parse_council_videos,
    parse_district,
    parse_ecoparc,
    parse_flood_nearby,
    parse_flood_zone,
    parse_news,
    parse_pond_rink,
    parse_public_notices,
    parse_rinks,
    parse_school_taxes,
    parse_snow_priority,
    parse_taxes,
    parse_winter_lots,
    sector_found,
    unpublished_assessment,
)
from .const import (
    ALERT_ZONES_URL,
    ALERTS_URL,
    ASSESSMENT_URL,
    BASE_URL,
    BEACH_DATA_URL,
    CACHE_NOTICE_MAX_AGE,
    CALENDAR_MAX_MONTHS,
    CALENDAR_URL,
    CATEGORY_MONTHS,
    CITY_CATEGORIES,
    COUNCIL_PAGE_URL,
    COUNCIL_VIDEOS_URL,
    DISTRICTS_URL,
    ECOPARC_URL,
    FLOOD_RADIUS,
    FLOOD_URL,
    LIBRARY_CALENDAR_URL,
    LIBRARY_CATEGORIES,
    NEWS_URL,
    POND_RINK_URL,
    POPUP_URL,
    PUBLIC_NOTICES_URL,
    RAW_MAX_LENGTH,
    REQUEST_TIMEOUT,
    RESULT_BAD_ANSWER,
    RESULT_CACHE,
    RESULT_HTTP_ERROR,
    RESULT_NO_NOTICE,
    RESULT_OK,
    RESULT_UNREACHABLE,
    RINK_LAYERS,
    RINKS_URL,
    SCHOOL_TAX_URL,
    SECTOR_LAYERS,
    SECTORS_URL,
    SNOW_PRIORITY_RADIUS,
    SNOW_PRIORITY_URL,
    TAXES_URL,
    WINTER_LOTS_URL,
)
from .parser import Notice, parse_response

# Le nom du propriétaire (Nom_propri) n'est jamais demandé.
ASSESSMENT_FIELDS = "No_civ,Nom_voie,Adresse_im,T_pre,B_pre,Imm_pre,Imm_vig,PCT"


@dataclass(frozen=True)
class Reading:
    """Une lecture d'une source : le résultat et comment elle s'est passée."""

    result: str
    notice: Notice | None = None
    http_status: int | None = None
    duration_ms: int | None = None
    error: str | None = None
    raw: str | None = None
    # Heure de la copie locale utilisée quand le site n'a pas répondu.
    cached_at: datetime | None = None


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


def _error_text(err: Exception) -> str:
    """Le message d'une erreur de réseau, sans adresse web : elle peut contenir la position de la maison."""
    if isinstance(err, TimeoutError):
        return "Délai dépassé"
    if isinstance(err, aiohttp.ClientResponseError | aiohttp.InvalidURL):
        # Ces erreurs contiennent toujours l'adresse demandée.
        return type(err).__name__
    return re.sub(r"https?://\S+", "(adresse masquée)", str(err)) or type(err).__name__


class _Timer:
    """Durée totale des requêtes d'une lecture."""

    def __init__(self) -> None:
        self.start = time.monotonic()
        self.status: int | None = None
        # Copie locale la plus vieille utilisée, et pourquoi le site n'a pas servi.
        self.cached_at: datetime | None = None
        self.cache_reason: str | None = None
        # Pages reçues du site, gardées en copie locale seulement si la lecture réussit au complet.
        self.pages: dict[str, str] = {}

    @property
    def elapsed(self) -> int:
        return round((time.monotonic() - self.start) * 1000)

    def reading(self, result: str, error: str | None = None, raw: str | None = None) -> Reading:
        if self.cached_at is not None and result in {RESULT_OK, RESULT_NO_NOTICE, RESULT_CACHE}:
            reason = self.cache_reason
            return Reading(RESULT_CACHE, None, self.status, self.elapsed, reason, raw, self.cached_at)
        return Reading(result, None, self.status, self.elapsed, error, raw)

    def used_cache(self, saved: datetime, reason: str | None) -> None:
        if self.cached_at is None or saved < self.cached_at:
            self.cached_at = saved
        self.cache_reason = reason

    def bad_answer(self, err: Exception, raw: str | None = None) -> VilleLAssomptionError:
        return VilleLAssomptionError(self.reading(RESULT_BAD_ANSWER, str(err), raw))


def _add_months(day: date, months: int) -> date:
    """Premier jour du mois, « months » mois plus tard (ou plus tôt)."""
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


class VilleLAssomptionClient:
    """Client du site web public de la Ville de L'Assomption."""

    def __init__(self, session: aiohttp.ClientSession, cache: ResponseCache | None = None) -> None:
        """Prépare le client. Avec une copie locale, une page injoignable est reprise de la copie."""
        self._session = session
        self.cache = cache

    def _done(self, timer: _Timer, result: str = RESULT_OK) -> Reading:
        """Lecture réussie : ses pages remplacent la copie locale."""
        if self.cache is not None:
            for key, body in timer.pages.items():
                self.cache.put(key, body)
        return timer.reading(result)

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
        """Une requête. Si le site ne répond pas, la copie locale sert. Sinon VilleLAssomptionError."""
        key = cache_key(method, url, params, data)
        try:
            body = await self._request(timer, method, url, params=params, data=data, headers=headers)
        except VilleLAssomptionError as err:
            saved = self.cache.get(key) if self.cache is not None else None
            if saved is None:
                raise
            timer.used_cache(saved[1], err.reading.error)
            return saved[0]
        timer.pages[key] = body
        return body

    async def _request(
        self,
        timer: _Timer,
        method: str,
        url: str,
        *,
        params: dict[str, str] | None,
        data: dict[str, str] | None,
        headers: dict[str, str] | None,
    ) -> str:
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
            raise VilleLAssomptionError(timer.reading(RESULT_UNREACHABLE, _error_text(err))) from err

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
        if timer.cached_at is not None:
            # Un avis repris d'une vieille copie ne dit rien sur la nuit à venir : règle d'hiver.
            if dt_util.utcnow() - timer.cached_at > CACHE_NOTICE_MAX_AGE:
                notice = None
            return replace(timer.reading(RESULT_CACHE, raw=raw), notice=notice)
        result = RESULT_OK if notice is not None else RESULT_NO_NOTICE
        return replace(self._done(timer, result), notice=notice, raw=raw)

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
        return CalendarData(tuple(events), first, last), self._done(timer)

    async def async_read_categories(
        self, today: date, keys: tuple[str, ...]
    ) -> tuple[dict[str, tuple[CityEvent, ...]], Reading]:
        """Lit les calendriers par catégorie (Ville et bibliothèque) du mois en cours et des suivants."""
        timer = _Timer()
        found: dict[str, tuple[CityEvent, ...]] = {}
        for key in keys:
            if key in LIBRARY_CATEGORIES:
                url, category = LIBRARY_CALENDAR_URL, LIBRARY_CATEGORIES[key]
            else:
                url, category = CALENDAR_URL, CITY_CATEGORIES[key]
            events: list[CityEvent] = []
            for offset in range(CATEGORY_MONTHS):
                month = _add_months(today, offset)
                body = await self._fetch(
                    timer,
                    url.format(month=month.month, year=month.year),
                    params={"categorie[]": str(category)},
                )
                try:
                    events.extend(
                        replace(event, kind=key, sector=None)
                        for event in parse_calendar(body, month.year, month.month)
                    )
                except ValueError as err:
                    raise timer.bad_answer(err, body[:RAW_MAX_LENGTH]) from err
            found[key] = tuple(sorted(events, key=lambda event: event.day))
        return found, self._done(timer)

    async def async_read_ecoparc(self) -> tuple[EcoparcHours, Reading]:
        """Lit les heures de l'écoparc sur le site de la MRC."""
        timer = _Timer()
        body = await self._fetch(timer, ECOPARC_URL)
        try:
            hours = parse_ecoparc(body)
        except ValueError as err:
            raise timer.bad_answer(err, body[:RAW_MAX_LENGTH]) from err
        return hours, self._done(timer)

    async def async_read_news(self) -> tuple[NewsItem, Reading]:
        """Lit la dernière nouvelle."""
        timer = _Timer()
        body = await self._fetch(timer, NEWS_URL)
        try:
            item = parse_news(body, BASE_URL)
        except ValueError as err:
            raise timer.bad_answer(err, body[:RAW_MAX_LENGTH]) from err
        return item, self._done(timer)

    async def async_read_beach(self) -> tuple[Beach, Reading]:
        """Lit l'état de la plage du parc Léo-Jacques. Hors saison, rien n'est écrit : pas une erreur."""
        timer = _Timer()
        data = await self._fetch_json(timer, BEACH_DATA_URL, {})
        try:
            beach = parse_beach(data)
        except ValueError as err:
            raise timer.bad_answer(err, json.dumps(data)[:RAW_MAX_LENGTH]) from err
        return beach, self._done(timer, RESULT_OK if beach.published else RESULT_NO_NOTICE)

    async def async_read_taxes(self) -> tuple[list[CityEvent], Reading]:
        """Lit les échéances des taxes municipales."""
        timer = _Timer()
        body = await self._fetch(timer, TAXES_URL)
        try:
            events = parse_taxes(body, TAXES_URL)
        except ValueError as err:
            raise timer.bad_answer(err, body[:RAW_MAX_LENGTH]) from err
        return events, self._done(timer)

    async def async_read_school_taxes(self) -> tuple[list[CityEvent], Reading]:
        """Lit les échéances de la taxe scolaire (Centre de services scolaire des Affluents)."""
        timer = _Timer()
        body = await self._fetch(timer, SCHOOL_TAX_URL)
        try:
            events = parse_school_taxes(body, SCHOOL_TAX_URL)
        except ValueError as err:
            raise timer.bad_answer(err, body[:RAW_MAX_LENGTH]) from err
        return events, self._done(timer)

    async def async_read_public_notices(self) -> tuple[list[PublicNotice], Reading]:
        """Lit la liste des avis publics."""
        timer = _Timer()
        body = await self._fetch(timer, PUBLIC_NOTICES_URL)
        try:
            notices = parse_public_notices(body)
        except ValueError as err:
            raise timer.bad_answer(err, body[:RAW_MAX_LENGTH]) from err
        return notices, self._done(timer)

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
        return alerts, self._done(timer)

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
        pond = await self._fetch_json(
            timer, POND_RINK_URL, {"where": "1=1", "outFields": "*", "returnGeometry": "false"}
        )
        try:
            rinks = parse_rinks(layers) + parse_pond_rink(pond)
        except ValueError as err:
            raise timer.bad_answer(err) from err
        return rinks, self._done(timer)

    async def async_read_winter_lots(
        self, home: tuple[float, float] | None
    ) -> tuple[list[WinterLot], Reading]:
        """Lit les stationnements permis la nuit l'hiver, triés du plus proche au plus loin."""
        timer = _Timer()
        data = await self._fetch_json(
            timer,
            WINTER_LOTS_URL,
            {
                "where": "1=1",
                "outFields": "Lieu,Adresse,NB_places,Heures",
                "returnGeometry": "true",
                "outSR": "4326",
            },
        )
        try:
            lots = parse_winter_lots(data, home)
        except ValueError as err:
            raise timer.bad_answer(err) from err
        return lots, self._done(timer)

    async def async_read_property(
        self, latitude: float, longitude: float, my_civic: int | None = None
    ) -> tuple[Property, Reading]:
        """Lit ce que les cartes disent de la maison. Le nom du propriétaire n'est jamais demandé.

        `my_civic` est le numéro civique de la maison, quand le lot au rôle en a un autre.
        """
        timer = _Timer()
        point = {
            "geometry": f"{longitude},{latitude}",
            "geometryType": "esriGeometryPoint",
            "inSR": "4326",
            "spatialRel": "esriSpatialRelIntersects",
            "returnGeometry": "false",
        }
        role = await self._fetch_json(timer, ASSESSMENT_URL, {**point, "outFields": ASSESSMENT_FIELDS})
        district = await self._fetch_json(
            timer, DISTRICTS_URL, {**point, "outFields": "NODISTRICT,District,CONSEILLER,Courriel,Telephone"}
        )
        streets = await self._fetch_json(
            timer,
            SNOW_PRIORITY_URL,
            {
                **point,
                "outFields": "Nom,Priorite",
                "distance": str(SNOW_PRIORITY_RADIUS),
                "units": "esriSRUnit_Meter",
                "returnGeometry": "true",
                "outSR": "4326",
                "maxAllowableOffset": "0.00005",
                "geometryPrecision": "6",
            },
        )
        try:
            lot = parse_assessment(role)
            found_district = parse_district(district)
            street = lot.street if lot else None
            snow = parse_snow_priority(streets, (latitude, longitude), street)
        except ValueError as err:
            raise timer.bad_answer(err) from err
        assessment = await self._house_assessment(timer, lot, my_civic)
        civic = my_civic if my_civic is not None else (lot.civic if lot else None)
        flood = await self._flood_zone(timer, (latitude, longitude), civic, street, nearby=my_civic is None)
        found = Property(assessment, found_district, snow, flood)
        nothing = lot is None and found_district is None and snow is None
        return found, self._done(timer, RESULT_NO_NOTICE if nothing else RESULT_OK)

    async def _house_assessment(
        self, timer: _Timer, lot: Assessment | None, my_civic: int | None
    ) -> Assessment | None:
        """La fiche de la maison elle-même, jamais celle d'un lot partagé (parc, terrain commun)."""
        if my_civic is None or (lot is not None and lot.civic == my_civic):
            if lot is not None and lot.building == 0:
                # Le point tombe sur un terrain sans bâtiment : la maison n'a pas sa fiche publique.
                return unpublished_assessment(None, lot.street)
            return lot
        street = lot.street if lot else None
        if not street:
            return unpublished_assessment(my_civic, None)
        quoted = street.replace("'", "''")
        listed = await self._fetch_json(
            timer,
            ASSESSMENT_URL,
            {
                "where": f"No_civ = {int(my_civic)} AND Nom_voie = '{quoted}'",
                "outFields": ASSESSMENT_FIELDS,
                "returnGeometry": "false",
            },
        )
        try:
            house = parse_assessment(listed)
        except ValueError as err:
            raise timer.bad_answer(err) from err
        return house or unpublished_assessment(my_civic, street)

    async def _flood_zone(
        self,
        timer: _Timer,
        home: tuple[float, float],
        civic: int | None,
        street: str | None,
        *,
        nearby: bool,
    ) -> FloodZone:
        """La maison sur la liste des zones inondables : par son adresse, sinon par proximité."""
        flood = FloodZone(False, None, None)
        if civic is not None and street:
            # La liste des zones inondables a les adresses en texte : cherche par numéro civique.
            listed = await self._fetch_json(
                timer,
                FLOOD_URL,
                {
                    "where": f"Adresse LIKE '%{int(civic)} %'",
                    "outFields": "Adresse,CategorieRisque",
                    "returnGeometry": "false",
                },
            )
            try:
                flood = parse_flood_zone(listed, civic, street)
            except ValueError as err:
                raise timer.bad_answer(err) from err
        if flood.in_zone or not nearby:
            return flood
        around = await self._fetch_json(
            timer,
            FLOOD_URL,
            {
                "geometry": f"{home[1]},{home[0]}",
                "geometryType": "esriGeometryPoint",
                "inSR": "4326",
                "spatialRel": "esriSpatialRelIntersects",
                "distance": str(FLOOD_RADIUS),
                "units": "esriSRUnit_Meter",
                "outFields": "Adresse,CategorieRisque",
                "returnGeometry": "true",
                "outSR": "4326",
            },
        )
        try:
            return parse_flood_nearby(around, home, FLOOD_RADIUS) or flood
        except ValueError as err:
            raise timer.bad_answer(err) from err

    async def async_read_council(self) -> tuple[Council, Reading]:
        """Lit la dernière vidéo d'une séance du conseil et les ordres du jour."""
        timer = _Timer()
        feed = await self._fetch(timer, COUNCIL_VIDEOS_URL)
        page = await self._fetch(timer, COUNCIL_PAGE_URL)
        try:
            videos = parse_council_videos(feed)
        except ValueError as err:
            raise timer.bad_answer(err, feed[:RAW_MAX_LENGTH]) from err
        try:
            agendas = parse_agendas(page, BASE_URL)
        except ValueError as err:
            raise timer.bad_answer(err, page[:RAW_MAX_LENGTH]) from err
        council = Council(videos[0] if videos else None, tuple(agendas))
        return council, self._done(timer)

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
                found = sector_found(data)
            except ValueError as err:
                raise timer.bad_answer(err) from err
            if found:
                self._done(timer)
                return sector
        self._done(timer)
        return None
