"""Calendriers : collectes, séances du conseil, activités, taxes municipales et licence pour chien."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .city import COLLECTION_KINDS, CityEvent, dog_licence_events
from .const import (
    CONF_DOG_LICENCE,
    DEVICE_CITY_CALENDARS,
    DEVICE_COLLECTION,
    DEVICE_DOG_LICENCE,
    DEVICE_TAXES,
    DOG_LICENCE_URL,
)
from .coordinator import CalendarCoordinator, TaxesCoordinator, VilleLAssomptionConfigEntry
from .entity import KeptDataEntity, VilleLAssomptionStaticEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VilleLAssomptionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute les calendriers des groupes activés."""
    data = entry.runtime_data
    entities: list[CalendarEntity] = []
    if data.calendar is not None:
        entities.extend(CityCalendar(data.calendar, kind) for kind in data.calendar.kinds)
    if data.taxes is not None:
        entities.append(TaxesCalendar(data.taxes))
    if CONF_DOG_LICENCE in data.groups:
        entities.append(DogLicenceCalendar(entry))
    async_add_entities(entities)


def _calendar_event(event: CityEvent) -> CalendarEvent:
    """Un événement d'une journée entière."""
    return CalendarEvent(
        start=event.day,
        end=event.day + timedelta(days=1),
        summary=event.title,
        description=event.url,
        uid=f"{event.day.isoformat()}_{event.title}",
    )


def _next(events: list[CityEvent]) -> CalendarEvent | None:
    """L'événement d'aujourd'hui, sinon le prochain."""
    today = dt_util.now().date()
    event = next((event for event in events if event.day >= today), None)
    return _calendar_event(event) if event else None


def _between(events: list[CityEvent], start: datetime, end: datetime) -> list[CalendarEvent]:
    """Les événements entre deux moments."""
    return [
        _calendar_event(event)
        for event in events
        if dt_util.start_of_local_day(event.day) < end
        and dt_util.start_of_local_day(event.day + timedelta(days=1)) > start
    ]


class CityCalendar(KeptDataEntity[CalendarCoordinator], CalendarEntity):
    """Les dates publiées par la Ville pour un type d'événement."""

    def __init__(self, coordinator: CalendarCoordinator, kind: str) -> None:
        """Prépare le calendrier."""
        if kind in COLLECTION_KINDS:
            # Le calendrier porte le nom de son appareil (ex. « Collecte : recyclage »).
            super().__init__(coordinator, f"calendrier_{kind}", device=DEVICE_COLLECTION.format(kind=kind))
            self._attr_name = None
        else:
            super().__init__(coordinator, f"calendrier_{kind}", device=DEVICE_CITY_CALENDARS)
        self.kind = kind

    @property
    def available(self) -> bool:
        """Disponible quand le calendrier est lu et le secteur connu."""
        return self.coordinator.has_data_for(self.kind)

    @property
    def event(self) -> CalendarEvent | None:
        """L'événement d'aujourd'hui, sinon le prochain."""
        return _next(self.coordinator.events(self.kind))

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Les événements entre deux moments."""
        return _between(self.coordinator.events(self.kind), start_date, end_date)


class TaxesCalendar(KeptDataEntity[TaxesCoordinator], CalendarEntity):
    """Les échéances des versements de taxes et l'envoi des comptes."""

    def __init__(self, coordinator: TaxesCoordinator) -> None:
        """Prépare le calendrier."""
        super().__init__(coordinator, "calendrier_taxes", device=DEVICE_TAXES)
        self._attr_name = None

    @property
    def event(self) -> CalendarEvent | None:
        """L'échéance d'aujourd'hui, sinon la prochaine."""
        return _next(self.coordinator.data or [])

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Les échéances entre deux moments."""
        return _between(self.coordinator.data or [], start_date, end_date)


class DogLicenceCalendar(VilleLAssomptionStaticEntity, CalendarEntity):
    """Rappels de la licence pour chien, d'après la règle fixe de la Ville."""

    def __init__(self, entry: VilleLAssomptionConfigEntry) -> None:
        """Prépare le calendrier."""
        super().__init__(entry, "calendrier_licence_chien", DEVICE_DOG_LICENCE)
        self._attr_name = None

    @staticmethod
    def _events(first: date, last: date) -> list[CityEvent]:
        """Les rappels des années de first à last."""
        return [
            event
            for year in range(first.year, last.year + 1)
            for event in dog_licence_events(year, DOG_LICENCE_URL)
        ]

    @property
    def event(self) -> CalendarEvent | None:
        """Le rappel d'aujourd'hui, sinon le prochain."""
        today = dt_util.now().date()
        return _next(self._events(today, date(today.year + 1, 1, 1)))

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Les rappels entre deux moments."""
        events = self._events(dt_util.as_local(start_date).date(), dt_util.as_local(end_date).date())
        return _between(events, start_date, end_date)
