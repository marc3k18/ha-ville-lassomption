"""Coordinateurs : une source de la Ville chacun, avec le détail de chaque lecture."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import CalendarData, Reading, VilleLAssomptionClient, VilleLAssomptionError
from .city import KIND_TAX_PAYMENT, SECTOR_KINDS, Alert, Beach, CityEvent, NewsItem, Rink
from .const import (
    ALERTS_INTERVAL,
    BEACH_INTERVAL,
    CALENDAR_INTERVAL,
    CONF_RADIUS,
    DEFAULT_RADIUS,
    DOMAIN,
    GROUP_DEFAULTS,
    ISSUE_BAD_ANSWER,
    NEWS_INTERVAL,
    RESULT_BAD_ANSWER,
    RINKS_INTERVAL,
    SOURCE_ALERTS,
    SOURCE_BEACH,
    SOURCE_CALENDAR,
    SOURCE_NEWS,
    SOURCE_PARKING,
    SOURCE_RINKS,
    SOURCE_TAXES,
    TAXES_INTERVAL,
    UPDATE_INTERVAL,
)
from .parser import Notice, ParkingState, parking_state

_LOGGER = logging.getLogger(__name__)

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
        self.last_success = self.last_attempt
        self._after_reading(reading)
        return data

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

    async def _async_fetch(self) -> tuple[Notice | None, Reading]:
        """Va chercher l'avis."""
        reading = await self.client.async_read()
        return reading.notice, reading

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
        return parking_state(self.data, dt_util.now())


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
        """Les événements de ce type, pour le secteur choisi."""
        if self.data is None:
            return []
        return [event for event in self.data.events if event.kind == kind and event.applies_to(self.sector)]

    def next_event(self, kind: str, today: date) -> CityEvent | None:
        """Le prochain événement de ce type, aujourd'hui compris."""
        return next((event for event in self.events(kind) if event.day >= today), None)

    def events_on(self, kind: str, day: date) -> list[CityEvent]:
        """Les événements de ce type ce jour-là."""
        return [event for event in self.events(kind) if event.day == day]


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
        self._seen: set[str] | None = None

    async def _async_fetch(self) -> tuple[list[Alert], Reading]:
        """Va chercher les alertes."""
        home = (self.hass.config.latitude, self.hass.config.longitude)
        alerts, reading = await self.client.async_read_alerts(home, dt_util.get_default_time_zone())
        now = dt_util.utcnow()
        # À la première lecture, tout est déjà connu : seules les suivantes signalent du neuf.
        if self._seen is None:
            self.new_alerts = []
        else:
            self.new_alerts = [a for a in alerts if a.uid not in self._seen and a.is_active(now)]
        self._seen = {alert.uid for alert in alerts}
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
    """Lit les échéances des taxes municipales deux fois par jour."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(hass, entry, client, SOURCE_TAXES, TAXES_INTERVAL)

    async def _async_fetch(self) -> tuple[list[CityEvent], Reading]:
        """Va chercher les échéances."""
        return await self.client.async_read_taxes()

    def next_payment(self, today: date) -> CityEvent | None:
        """Le prochain versement, aujourd'hui compris."""
        return next(
            (e for e in self.data or [] if e.kind == KIND_TAX_PAYMENT and e.day >= today),
            None,
        )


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
        ]
        return [source for source in found if source is not None]
