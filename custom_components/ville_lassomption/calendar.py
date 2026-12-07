"""Calendriers : un par type de collecte, plus les séances du conseil et les activités de la Ville."""

from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .city import CALENDAR_KINDS, CityEvent
from .coordinator import CalendarCoordinator, VilleLAssomptionConfigEntry
from .entity import KeptDataEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VilleLAssomptionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute les calendriers."""
    calendar = entry.runtime_data.calendar
    async_add_entities(CityCalendar(calendar, kind) for kind in CALENDAR_KINDS)


def _calendar_event(event: CityEvent) -> CalendarEvent:
    """Un événement d'une journée entière."""
    return CalendarEvent(
        start=event.day,
        end=event.day + timedelta(days=1),
        summary=event.title,
        description=event.url,
        uid=f"{event.day.isoformat()}_{event.title}",
    )


class CityCalendar(KeptDataEntity[CalendarCoordinator], CalendarEntity):
    """Les dates publiées par la Ville pour un type d'événement."""

    def __init__(self, coordinator: CalendarCoordinator, kind: str) -> None:
        """Prépare le calendrier."""
        super().__init__(coordinator, f"calendrier_{kind}")
        self.kind = kind

    @property
    def available(self) -> bool:
        """Disponible quand le calendrier est lu et le secteur connu."""
        return self.coordinator.has_data_for(self.kind)

    @property
    def event(self) -> CalendarEvent | None:
        """L'événement d'aujourd'hui, sinon le prochain."""
        event = self.coordinator.next_event(self.kind, dt_util.now().date())
        return _calendar_event(event) if event else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Les événements entre deux moments."""
        return [
            _calendar_event(event)
            for event in self.coordinator.events(self.kind)
            if dt_util.start_of_local_day(event.day) < end_date
            and dt_util.start_of_local_day(event.day + timedelta(days=1)) > start_date
        ]
