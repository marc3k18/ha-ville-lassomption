"""Coordinateurs : une source de la Ville chacun, avec le détail de chaque lecture."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, time as time_of_day, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import CalendarData, Reading, VilleLAssomptionClient, VilleLAssomptionError
from .cache import ResponseCache
from .city import (
    KIND_SCHOOL_TAX_PAYMENT,
    KIND_TAX_PAYMENT,
    SECTOR_KINDS,
    TITLE_KINDS,
    WATERING_HOURS,
    Alert,
    Beach,
    CityEvent,
    Council,
    EcoparcHours,
    NewsItem,
    Property,
    PublicNotice,
    Rink,
    WinterLot,
    in_watering_season,
    merge_tax_events,
    next_watering_period,
    tax_reminders,
    title_kind,
    watering_ban,
    watering_day,
    watering_periods,
)
from .const import (
    ALERTS_INTERVAL,
    BEACH_INTERVAL,
    CACHE_STALE_AFTER,
    CALENDAR_INTERVAL,
    CATEGORIES_INTERVAL,
    CONF_MY_CIVIC,
    CONF_RADIUS,
    COUNCIL_INTERVAL,
    DEFAULT_RADIUS,
    DOMAIN,
    ECOPARC_INTERVAL,
    GROUP_DEFAULTS,
    ISSUE_BAD_ANSWER,
    ISSUE_STALE_CACHE,
    NEWS_INTERVAL,
    PROPERTY_INTERVAL,
    PUBLIC_NOTICES_INTERVAL,
    RESULT_BAD_ANSWER,
    RESULT_CACHE,
    RESULT_NO_NOTICE,
    RESULT_OK,
    RINKS_INTERVAL,
    SCHOOL_TAX_INTERVAL,
    SOURCE_ALERTS,
    SOURCE_BEACH,
    SOURCE_CALENDAR,
    SOURCE_CATEGORIES,
    SOURCE_COUNCIL,
    SOURCE_ECOPARC,
    SOURCE_NEWS,
    SOURCE_PARKING,
    SOURCE_PROPERTY,
    SOURCE_PUBLIC_NOTICES,
    SOURCE_RINKS,
    SOURCE_SCHOOL_TAX,
    SOURCE_TAXES,
    SOURCE_WINTER_LOTS,
    TAXES_INTERVAL,
    UPDATE_INTERVAL,
    WINTER_LOTS_INTERVAL,
)
from .parser import Notice, ParkingState, parking_state

_LOGGER = logging.getLogger(__name__)

# Notes gardées avec la copie locale.
NOTE_ALERTS = "alertes_vues"
NOTE_NOTICE = "avis_apparu"

type VilleLAssomptionConfigEntry = ConfigEntry[VilleLAssomptionData]


def enabled_groups(options: Mapping[str, Any]) -> frozenset[str]:
    """Les groupes activés. Une entrée d'avant les groupes prend les valeurs par défaut."""
    return frozenset(group for group, default in GROUP_DEFAULTS.items() if options.get(group, default))


class SourceCoordinator[T](DataUpdateCoordinator[T]):
    """Lit une source à intervalle fixe et garde le détail de la dernière lecture."""

    config_entry: VilleLAssomptionConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
        source: str,
        interval: timedelta,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN}_{source}",
            update_interval=interval,
            always_update=True,
        )
        self.client = client
        self.source = source
        self.last_reading: Reading | None = None
        self.last_attempt: datetime | None = None
        self.last_success: datetime | None = None

    async def _async_fetch(self) -> tuple[T, Reading]:
        """Va chercher les données et le détail de la lecture."""
        raise NotImplementedError

    def _after_reading(self, reading: Reading) -> None:
        """Après chaque lecture, réussie ou non."""

    async def _async_update_data(self) -> T:
        """Lit la source."""
        self.last_attempt = dt_util.utcnow()
        try:
            data, reading = await self._async_fetch()
        except VilleLAssomptionError as err:
            self.last_reading = err.reading
            self._after_reading(err.reading)
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key=err.reading.result,
                translation_placeholders={"error": err.reading.error or ""},
            ) from err
        self.last_reading = reading
        if reading.result != RESULT_CACHE:
            self.last_success = self.last_attempt
        self._check_cache_age(reading)
        self._after_reading(reading)
        return data

    def _check_cache_age(self, reading: Reading) -> None:
        """Réparation tant qu'une source vit sur une copie locale de plus de deux jours."""
        issue_id = f"{ISSUE_STALE_CACHE}_{self.source}"
        if reading.cached_at is not None and dt_util.utcnow() - reading.cached_at > CACHE_STALE_AFTER:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_STALE_CACHE,
                translation_placeholders={
                    "source": self.source,
                    "date": dt_util.as_local(reading.cached_at).strftime("%Y-%m-%d %H:%M"),
                },
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)

    @property
    def next_attempt(self) -> datetime | None:
        """Heure prévue de la prochaine lecture."""
        if self.last_attempt is None or self.update_interval is None:
            return None
        return self.last_attempt + self.update_interval

    def diagnostics(self) -> dict[str, Any]:
        """Détail de la dernière lecture, pour les diagnostics."""
        reading = self.last_reading
        return {
            "last_update_success": self.last_update_success,
            "last_attempt": self.last_attempt.isoformat() if self.last_attempt else None,
            "last_success": self.last_success.isoformat() if self.last_success else None,
            "next_attempt": self.next_attempt.isoformat() if self.next_attempt else None,
            "cached_at": reading.cached_at.isoformat() if reading and reading.cached_at else None,
            "reading": (
                {
                    "result": reading.result,
                    "http_status": reading.http_status,
                    "duration_ms": reading.duration_ms,
                    "error": reading.error,
                    "raw": reading.raw,
                }
                if reading
                else None
            ),
        }


class VilleLAssomptionCoordinator(SourceCoordinator[Notice | None]):
    """Lit l'avis de la page d'accueil aux 15 minutes."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_PARKING, UPDATE_INTERVAL)
        noted = client.cache.recall(NOTE_NOTICE) if client.cache is not None else None
        # Texte de l'avis affiché et heure (UTC) où il est apparu.
        self._first_seen: tuple[str, str] | None = (noted[0], noted[1]) if noted else None

    async def _async_fetch(self) -> tuple[Notice | None, Reading]:
        """Va chercher l'avis."""
        reading = await self.client.async_read()
        self._note_first_seen(reading)
        return reading.notice, reading

    def _note_first_seen(self, reading: Reading) -> None:
        """Note quand l'avis affiché est apparu, même après un redémarrage."""
        if reading.notice is None:
            if reading.result in {RESULT_OK, RESULT_NO_NOTICE}:
                self._first_seen = None
        elif self._first_seen is None or self._first_seen[0] != reading.notice.normalized:
            self._first_seen = (reading.notice.normalized, dt_util.utcnow().isoformat())
        if self.client.cache is not None:
            self.client.cache.remember(NOTE_NOTICE, list(self._first_seen) if self._first_seen else None)

    @property
    def notice_first_seen(self) -> datetime | None:
        """Heure locale où l'avis affiché est apparu."""
        seen = dt_util.parse_datetime(self._first_seen[1]) if self._first_seen else None
        return dt_util.as_local(seen) if seen else None

    def _after_reading(self, reading: Reading) -> None:
        """Avis de réparation tant que la Ville répond dans un format inconnu."""
        if reading.result == RESULT_BAD_ANSWER:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_BAD_ANSWER,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_BAD_ANSWER,
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_BAD_ANSWER)

    @property
    def parking(self) -> ParkingState:
        """Décision de stationnement pour la nuit en cours."""
        return parking_state(self.data, dt_util.now(), self.notice_first_seen)


class CalendarCoordinator(SourceCoordinator[CalendarData]):
    """Lit le calendrier de la Ville deux fois par jour."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
        sector: str | None,
        kinds: tuple[str, ...],
    ) -> None:
        """Prépare le coordinateur pour les types d'événements des groupes activés."""
        super().__init__(hass, entry, client, SOURCE_CALENDAR, CALENDAR_INTERVAL)
        self.sector = sector
        self.kinds = kinds

    async def _async_fetch(self) -> tuple[CalendarData, Reading]:
        """Va chercher les mois publiés."""
        return await self.client.async_read_calendar(dt_util.now().date())

    def has_data_for(self, kind: str) -> bool:
        """Vrai si on peut répondre pour ce type (calendrier lu et secteur connu au besoin)."""
        return self.data is not None and (kind not in SECTOR_KINDS or self.sector is not None)

    def events(self, kind: str) -> list[CityEvent]:
        """Les événements de ce type, pour le secteur choisi.

        Les événements saisonniers et les rappels de taxes sont repérés par leur titre : ils restent
        aussi dans les activités.
        """
        if self.data is None:
            return []
        if kind in TITLE_KINDS:
            return [event for event in self.data.events if title_kind(event.title) == kind]
        return [event for event in self.data.events if event.kind == kind and event.applies_to(self.sector)]

    def next_event(self, kind: str, today: date) -> CityEvent | None:
        """Le prochain événement de ce type, aujourd'hui compris."""
        return next((event for event in self.events(kind) if event.day >= today), None)

    def events_on(self, kind: str, day: date) -> list[CityEvent]:
        """Les événements de ce type ce jour-là."""
        return [event for event in self.events(kind) if event.day == day]


class CategoriesCoordinator(SourceCoordinator[dict[str, tuple[CityEvent, ...]]]):
    """Lit les calendriers par catégorie (Ville et bibliothèque) deux fois par jour."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
        keys: tuple[str, ...],
    ) -> None:
        """Prépare le coordinateur pour les catégories des groupes activés."""
        super().__init__(hass, entry, client, SOURCE_CATEGORIES, CATEGORIES_INTERVAL)
        self.keys = keys

    async def _async_fetch(self) -> tuple[dict[str, tuple[CityEvent, ...]], Reading]:
        """Va chercher chaque catégorie."""
        return await self.client.async_read_categories(dt_util.now().date(), self.keys)

    def events(self, key: str) -> list[CityEvent]:
        """Les événements d'une catégorie."""
        return list((self.data or {}).get(key, ()))


class EcoparcCoordinator(SourceCoordinator[EcoparcHours]):
    """Lit les heures de l'écoparc une fois par jour."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_ECOPARC, ECOPARC_INTERVAL)

    async def _async_fetch(self) -> tuple[EcoparcHours, Reading]:
        """Va chercher les heures."""
        return await self.client.async_read_ecoparc()


class AlertsCoordinator(SourceCoordinator[list[Alert]]):
    """Lit la carte Info-Travaux aux 15 minutes et repère les nouvelles alertes."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_ALERTS, ALERTS_INTERVAL)
        self.radius = float(entry.options.get(CONF_RADIUS, DEFAULT_RADIUS))
        self.new_alerts: list[Alert] = []
        # Les alertes déjà vues, gardées d'un démarrage à l'autre. None à la toute première lecture.
        noted = client.cache.recall(NOTE_ALERTS) if client.cache is not None else None
        self._seen: set[str] | None = set(noted) if noted is not None else None

    async def _async_fetch(self) -> tuple[list[Alert], Reading]:
        """Va chercher les alertes."""
        home = (self.hass.config.latitude, self.hass.config.longitude)
        alerts, reading = await self.client.async_read_alerts(home, dt_util.get_default_time_zone())
        now = dt_util.utcnow()
        # À la toute première lecture, tout est déjà connu : seules les suivantes signalent du neuf.
        if self._seen is None:
            self.new_alerts = []
        else:
            self.new_alerts = [a for a in alerts if a.uid not in self._seen and a.is_active(now)]
        self._seen = {alert.uid for alert in alerts}
        if self.client.cache is not None:
            self.client.cache.remember(NOTE_ALERTS, sorted(self._seen))
        return alerts, reading

    def active(self) -> list[Alert]:
        """Les alertes en cours ou à venir."""
        now = dt_util.utcnow()
        return [alert for alert in self.data or [] if alert.is_active(now)]

    def near(self) -> list[Alert]:
        """Les alertes en cours près de la maison."""
        return [alert for alert in self.active() if alert.is_near(self.radius)]


class NewsCoordinator(SourceCoordinator[NewsItem]):
    """Lit la dernière nouvelle de la Ville chaque heure."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_NEWS, NEWS_INTERVAL)

    async def _async_fetch(self) -> tuple[NewsItem, Reading]:
        """Va chercher la nouvelle."""
        return await self.client.async_read_news()


class TaxesCoordinator(SourceCoordinator[list[CityEvent]]):
    """Lit les échéances des taxes municipales deux fois par jour.

    Le calendrier de la Ville, s'il est lu, donne une deuxième source : ses rappels de versements
    complètent la page Paiement de taxes (dates de l'année publiées dans le calendrier avant la page,
    ou page illisible).
    """

    payment_kind = KIND_TAX_PAYMENT
    source_name = SOURCE_TAXES
    source_interval = TAXES_INTERVAL

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
        calendar: CalendarCoordinator | None = None,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, self.source_name, self.source_interval)
        self.calendar = calendar

    async def _async_fetch(self) -> tuple[list[CityEvent], Reading]:
        """Va chercher les échéances."""
        return await self.client.async_read_taxes()

    @property
    def has_data(self) -> bool:
        """Vrai dès qu'une des deux sources a été lue."""
        return self.data is not None or (self.calendar is not None and self.calendar.data is not None)

    def events(self) -> list[CityEvent]:
        """Les échéances de la page, complétées par les rappels du calendrier."""
        reminders = tax_reminders(self.calendar.data.events) if self.calendar and self.calendar.data else []
        return merge_tax_events(list(self.data or []), reminders)

    def next_payment(self, today: date) -> CityEvent | None:
        """Le prochain versement, aujourd'hui compris."""
        return next(
            (e for e in self.events() if e.kind == self.payment_kind and e.day >= today),
            None,
        )


class SchoolTaxCoordinator(TaxesCoordinator):
    """Lit les échéances de la taxe scolaire (Centre de services scolaire des Affluents) une fois par jour."""

    payment_kind = KIND_SCHOOL_TAX_PAYMENT
    source_name = SOURCE_SCHOOL_TAX
    source_interval = SCHOOL_TAX_INTERVAL

    async def _async_fetch(self) -> tuple[list[CityEvent], Reading]:
        """Va chercher les échéances."""
        return await self.client.async_read_school_taxes()


class PublicNoticesCoordinator(SourceCoordinator[list[PublicNotice]]):
    """Lit la liste des avis publics de la Ville aux 3 heures."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_PUBLIC_NOTICES, PUBLIC_NOTICES_INTERVAL)

    async def _async_fetch(self) -> tuple[list[PublicNotice], Reading]:
        """Va chercher les avis."""
        return await self.client.async_read_public_notices()


class BeachCoordinator(SourceCoordinator[Beach]):
    """Lit l'état de la plage du parc Léo-Jacques chaque heure."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_BEACH, BEACH_INTERVAL)

    async def _async_fetch(self) -> tuple[Beach, Reading]:
        """Va chercher l'état de la plage."""
        return await self.client.async_read_beach()


class RinksCoordinator(SourceCoordinator[list[Rink]]):
    """Lit l'état des patinoires extérieures aux 30 minutes."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_RINKS, RINKS_INTERVAL)

    async def _async_fetch(self) -> tuple[list[Rink], Reading]:
        """Va chercher les patinoires."""
        return await self.client.async_read_rinks()

    def rink(self, key: str) -> Rink | None:
        """Une patinoire, par sa clé."""
        return next((rink for rink in self.data or [] if rink.key == key), None)


class WinterLotsCoordinator(SourceCoordinator[list[WinterLot]]):
    """Lit les stationnements permis la nuit l'hiver une fois par jour."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_WINTER_LOTS, WINTER_LOTS_INTERVAL)

    async def _async_fetch(self) -> tuple[list[WinterLot], Reading]:
        """Va chercher les stationnements, triés à partir de la maison."""
        home = (self.hass.config.latitude, self.hass.config.longitude)
        return await self.client.async_read_winter_lots(home)


class PropertyCoordinator(SourceCoordinator[Property]):
    """Lit une fois par semaine ce que les cartes de la Ville disent de la maison."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_PROPERTY, PROPERTY_INTERVAL)

    async def _async_fetch(self) -> tuple[Property, Reading]:
        """Va chercher le rôle, le district, la rue et la zone inondable de la maison."""
        civic = self.config_entry.options.get(CONF_MY_CIVIC)
        return await self.client.async_read_property(
            self.hass.config.latitude,
            self.hass.config.longitude,
            int(civic) if isinstance(civic, int | float) else None,
        )


class CouncilCoordinator(SourceCoordinator[Council]):
    """Lit la dernière vidéo d'une séance du conseil et les ordres du jour aux 6 heures."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_COUNCIL, COUNCIL_INTERVAL)

    async def _async_fetch(self) -> tuple[Council, Reading]:
        """Va chercher les vidéos et les ordres du jour."""
        return await self.client.async_read_council()


# Une nouvelle de plus de deux semaines ne compte plus pour une interdiction d'arrosage.
WATERING_NEWS_DAYS = 14


def french_time(moment: datetime | time_of_day) -> str:
    """Ex. : « 8 h 30 », « 17 h »."""
    if moment.hour == 0 and moment.minute == 0:
        return "minuit"
    return f"{moment.hour} h {moment.minute:02d}" if moment.minute else f"{moment.hour} h"


@dataclass
class WateringRule:
    """La règle d'arrosage pour la maison, et l'interdiction temporaire lue dans l'avis ou les nouvelles."""

    parity: str
    system: str
    parking: VilleLAssomptionCoordinator | None = None
    news: NewsCoordinator | None = None

    @property
    def sources(self) -> list[SourceCoordinator[Any]]:
        """Les sources qui peuvent annoncer une interdiction."""
        return [source for source in (self.parking, self.news) if source is not None]

    def ban(self) -> str | None:
        """Le texte de l'interdiction temporaire en vigueur, s'il y en a une."""
        texts: list[str] = []
        if self.parking is not None and self.parking.data is not None:
            texts.append(f"{self.parking.data.title} : {self.parking.data.text}")
        if self.news is not None and (item := self.news.data) is not None:
            today = dt_util.now().date()
            if item.published is None or (today - item.published).days <= WATERING_NEWS_DAYS:
                texts.append(f"{item.title} : {item.text}")
        return watering_ban(texts)

    def hours_text(self) -> str:
        """Ex. : « de 6 h à 8 h et de 19 h à 22 h »."""
        return " et ".join(
            f"de {start} h à {'minuit' if end == 24 else f'{end} h'}"
            for start, end in WATERING_HOURS[self.system]
        )

    def periods(self, day: date) -> list[tuple[datetime, datetime]]:
        """Les périodes permises ce jour-là (sans tenir compte d'une interdiction)."""
        return watering_periods(day, self.parity, self.system, dt_util.get_default_time_zone())

    def is_watering_day(self, day: date) -> bool:
        """Vrai si c'est un jour d'arrosage pour cette adresse."""
        return watering_day(day, self.parity)

    def next_period(self, now: datetime) -> tuple[datetime, datetime] | None:
        """La période en cours, sinon la prochaine."""
        return next_watering_period(now, self.parity, self.system, dt_util.get_default_time_zone())

    def allowed_now(self, now: datetime) -> bool:
        """Vrai si l'arrosage est permis maintenant."""
        period = self.next_period(now)
        return period is not None and period[0] <= now < period[1] and self.ban() is None

    def allowed_today(self, today: date) -> bool:
        """Vrai si c'est un jour d'arrosage et qu'aucune interdiction n'est en vigueur."""
        return self.is_watering_day(today) and self.ban() is None

    def reason(self, now: datetime) -> str:
        """Pourquoi l'arrosage est permis ou non, en une phrase."""
        today = dt_util.as_local(now).date()
        if (ban := self.ban()) is not None:
            return f"Interdiction temporaire de la Ville : {ban[:200]}"
        if not in_watering_season(today):
            return "Hors saison : l'arrosage des pelouses est permis du 1er mai au 15 septembre."
        day_kind = "pair" if today.day % 2 == 0 else "impair"
        if not self.is_watering_day(today):
            return f"Jour {day_kind} : pas un jour d'arrosage pour un numéro civique {self.parity}."
        period = self.next_period(now)
        if period is not None and period[0] <= now < period[1]:
            return f"Arrosage permis jusqu'à {french_time(dt_util.as_local(period[1]))}."
        return f"Jour d'arrosage, hors des heures permises ({self.hours_text()})."


@dataclass
class VilleLAssomptionData:
    """Les coordinateurs d'une entrée : None quand le groupe est désactivé."""

    parking: VilleLAssomptionCoordinator | None = None
    calendar: CalendarCoordinator | None = None
    alerts: AlertsCoordinator | None = None
    news: NewsCoordinator | None = None
    rinks: RinksCoordinator | None = None
    taxes: TaxesCoordinator | None = None
    beach: BeachCoordinator | None = None
    categories: CategoriesCoordinator | None = None
    ecoparc: EcoparcCoordinator | None = None
    public_notices: PublicNoticesCoordinator | None = None
    school_tax: SchoolTaxCoordinator | None = None
    winter_lots: WinterLotsCoordinator | None = None
    my_property: PropertyCoordinator | None = None
    council: CouncilCoordinator | None = None
    # Une règle par système d'arrosage (boyau, gicleurs).
    watering: dict[str, WateringRule] | None = None
    # La copie locale, écrite sur le disque avant un rechargement.
    cache: ResponseCache | None = None
    # L'appareil technique, parent des appareils des groupes.
    main_device_id: str | None = None
    # Groupes activés (options), clés des entités et des appareils créés, pour retirer ceux des groupes
    # désactivés.
    groups: frozenset[str] = frozenset()
    entity_keys: set[str] = field(default_factory=set)
    device_keys: set[str | None] = field(default_factory=set)

    @property
    def sources(self) -> list[SourceCoordinator[Any]]:
        """Les sources lues."""
        found: list[SourceCoordinator[Any] | None] = [
            self.parking,
            self.calendar,
            self.alerts,
            self.news,
            self.rinks,
            self.taxes,
            self.beach,
            self.categories,
            self.ecoparc,
            self.public_notices,
            self.school_tax,
            self.winter_lots,
            self.my_property,
            self.council,
        ]
        return [source for source in found if source is not None]
