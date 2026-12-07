"""Événement : une nouvelle alerte sur la carte Info-Travaux de la Ville."""

from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEVICE_ALERTS, EVENT_NEW_ALERT
from .coordinator import AlertsCoordinator, VilleLAssomptionConfigEntry
from .entity import VilleLAssomptionEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VilleLAssomptionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute l'entité d'événement, si les alertes sont activées."""
    if (alerts := entry.runtime_data.alerts) is not None:
        async_add_entities([NewAlertEvent(alerts)])


class NewAlertEvent(VilleLAssomptionEntity[AlertsCoordinator], EventEntity):
    """Se déclenche à chaque nouvelle alerte, avec le titre, le texte et la distance."""

    _attr_event_types = [EVENT_NEW_ALERT]

    def __init__(self, coordinator: AlertsCoordinator) -> None:
        """Prépare l'entité."""
        super().__init__(coordinator, EVENT_NEW_ALERT, device=DEVICE_ALERTS)
        self._fired: set[str] = set()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Déclenche l'événement pour chaque alerte pas encore signalée."""
        for alert in self.coordinator.new_alerts:
            if alert.uid in self._fired:
                continue
            self._fired.add(alert.uid)
            self._trigger_event(EVENT_NEW_ALERT, alert.as_dict(self.coordinator.radius))
            self.async_write_ha_state()
        self.async_write_ha_state()
