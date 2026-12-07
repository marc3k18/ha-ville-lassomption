"""Capteur binaire : allumé quand le stationnement de nuit dans la rue est permis."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VilleLAssomptionConfigEntry, VilleLAssomptionCoordinator
from .entity import VilleLAssomptionDiagnosticEntity, VilleLAssomptionEntity
from .sensor import parking_attributes

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VilleLAssomptionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute les capteurs binaires."""
    coordinator = entry.runtime_data
    async_add_entities([ParkingAllowedBinarySensor(coordinator), SiteReachableBinarySensor(coordinator)])


class ParkingAllowedBinarySensor(VilleLAssomptionEntity, BinarySensorEntity):
    """Allumé quand le stationnement de nuit dans la rue est permis."""

    def __init__(self, coordinator: VilleLAssomptionCoordinator) -> None:
        """Prépare le capteur binaire."""
        super().__init__(coordinator, "stationnement_nuit_permis")

    @property
    def is_on(self) -> bool:
        """Vrai si le stationnement est permis."""
        return self.coordinator.parking.allowed

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Explique pourquoi cet état a été choisi."""
        return parking_attributes(self.coordinator)


class SiteReachableBinarySensor(VilleLAssomptionDiagnosticEntity, BinarySensorEntity):
    """Allumé quand la dernière lecture du site de la Ville a réussi."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: VilleLAssomptionCoordinator) -> None:
        """Prépare le capteur binaire."""
        super().__init__(coordinator, "site_joignable")

    @property
    def is_on(self) -> bool:
        """Vrai si la dernière lecture a réussi."""
        return self.coordinator.last_update_success
