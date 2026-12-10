"""Calendriers : collectes, conseil, activités, événements saisonniers, taxes et rappels fixes."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .city import (
    COLLECTION_KINDS,
    KIND_TAX_REMINDER,
    SEASONAL_KINDS,
    CityEvent,
    dog_licence_events,
    water_meter_events,
)
from .const import (
    CONF_DOG_LICENCE,
    CONF_WATER_METER,
    DEVICE_CITY_CALENDARS,
    DEVICE_COLLECTION,
    DEVICE_DOG_LICENCE,
    DEVICE_LIBRARY,
    DEVICE_SCHOOL_TAX,
    DEVICE_SEASONAL,
    DEVICE_TAXES,
    DEVICE_WATER_METER,
    DOG_LICENCE_URL,
    LIBRARY_CATEGORIES,
    WATER_METER_URL,
)
from .coordinator import (
    CalendarCoordinator,
    CategoriesCoordinator,
    TaxesCoordinator,
    VilleLAssomptionConfigEntry,
)
from .entity import KeptDataEntity, VilleLAssomptionStaticEntity
from .schedules import EcoparcCalendar, WateringCalendar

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
        entities.extend(
            CityCalendar(data.calendar, kind) for kind in data.calendar.kinds if kind != KIND_TAX_REMINDER
        )
    if data.categories is not None:
        entities.extend(CategoryCalendar(data.categories, key) for key in data.categories.keys)
    if data.taxes is not None:
        entities.append(TaxesCalendar(data.taxes, "calendrier_taxes", DEVICE_TAXES))
    if data.school_tax is not None:
        entities.append(TaxesCalendar(data.school_tax, "calendrier_taxe_scolaire", DEVICE_SCHOOL_TAX))
    if CONF_DOG_LICENCE in data.groups:
        entities.append(
            RuleCalendar(
                entry, "calendrier_licence_chien", DEVICE_DOG_LICENCE, dog_licence_events, DOG_LICENCE_URL
            )
        )
    if CONF_WATER_METER in data.groups:
        entities.append(
            RuleCalendar(
                entry, "calendrier_compteur_eau", DEVICE_WATER_METER, water_meter_events, WATER_METER_URL
            )
        )
    if data.watering is not None:
        entities.extend(WateringCalendar(entry, system) for system in data.watering)
    if data.ecoparc is not None:
        entities.append(EcoparcCalendar(data.ecoparc))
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
        elif kind in SEASONAL_KINDS:
            super().__init__(coordinator, f"calendrier_{kind}", device=DEVICE_SEASONAL)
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


class CategoryCalendar(KeptDataEntity[CategoriesCoordinator], CalendarEntity):
    """Les événements d'une catégorie du calendrier de la Ville ou de la bibliothèque."""

    def __init__(self, coordinator: CategoriesCoordinator, key: str) -> None:
        """Prépare le calendrier."""
        device = DEVICE_LIBRARY if key in LIBRARY_CATEGORIES else DEVICE_CITY_CALENDARS
        super().__init__(coordinator, f"calendrier_{key}", device=device)
        self.key = key

    @property
    def event(self) -> CalendarEvent | None:
        """L'événement d'aujourd'hui, sinon le prochain."""
        return _next(self.coordinator.events(self.key))

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Les événements entre deux moments."""
        return _between(self.coordinator.events(self.key), start_date, end_date)


class TaxesCalendar(KeptDataEntity[TaxesCoordinator], CalendarEntity):
    """Les échéances des versements et l'envoi des comptes (taxes municipales ou taxe scolaire)."""

    def __init__(self, coordinator: TaxesCoordinator, key: str, device: str) -> None:
        """Prépare le calendrier. Il porte le nom de son appareil."""
        super().__init__(coordinator, key, device=device)
        self._attr_name = None

    @property
    def available(self) -> bool:
        """Disponible dès qu'une source des échéances a été lue."""
        return self.coordinator.has_data

    @property
    def event(self) -> CalendarEvent | None:
        """L'échéance d'aujourd'hui, sinon la prochaine."""
        return _next(self.coordinator.events())

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Les échéances entre deux moments."""
        return _between(self.coordinator.events(), start_date, end_date)


class RuleCalendar(VilleLAssomptionStaticEntity, CalendarEntity):
    """Rappels tirés d'une règle fixe de la Ville (licence pour chien, lecture du compteur d'eau)."""

    def __init__(
        self,
        entry: VilleLAssomptionConfigEntry,
        key: str,
        device: str,
        rule: Callable[[int, str | None], list[CityEvent]],
        url: str,
    ) -> None:
        """Prépare le calendrier."""
        super().__init__(entry, key, device)
        self._attr_name = None
        self._rule = rule
        self._url = url

    def _events(self, first: date, last: date) -> list[CityEvent]:
        """Les rappels des années de first à last."""
        return [event for year in range(first.year, last.year + 1) for event in self._rule(year, self._url)]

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
