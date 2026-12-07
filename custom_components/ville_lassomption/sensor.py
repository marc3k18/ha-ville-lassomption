"""Capteurs : état du stationnement de nuit et avis de la page d'accueil."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PARKING_PAGE_URL
from .coordinator import VilleLAssomptionConfigEntry, VilleLAssomptionCoordinator
from .entity import VilleLAssomptionEntity
from .parser import STATUS_ALLOWED, STATUS_FORBIDDEN

PARALLEL_UPDATES = 0
MAX_STATE_LENGTH = 255


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VilleLAssomptionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute les capteurs."""
    coordinator = entry.runtime_data
    async_add_entities([ParkingSensor(coordinator), NoticeSensor(coordinator)])


def parking_attributes(coordinator: VilleLAssomptionCoordinator) -> dict[str, Any]:
    """Attributs communs aux entités de stationnement."""
    state = coordinator.parking
    return {
        "source": state.source,
        "nuit": state.night.isoformat(),
        "nuit_de_l_avis": state.notice_night.isoformat() if state.notice_night else None,
        "avis": state.notice.text if state.notice else None,
        "page": PARKING_PAGE_URL,
    }


class ParkingSensor(VilleLAssomptionEntity, SensorEntity):
    """Stationnement de nuit dans la rue : permis ou interdit."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [STATUS_ALLOWED, STATUS_FORBIDDEN]

    def __init__(self, coordinator: VilleLAssomptionCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "stationnement_nuit")

    @property
    def native_value(self) -> str:
        """Retourne l'état."""
        return self.coordinator.parking.status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Explique pourquoi cet état a été choisi."""
        return parking_attributes(self.coordinator)


class NoticeSensor(VilleLAssomptionEntity, SensorEntity):
    """L'avis du pop-up de la page d'accueil, peu importe le sujet."""

    def __init__(self, coordinator: VilleLAssomptionCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "avis_accueil")

    @property
    def native_value(self) -> str | None:
        """Titre de l'avis, ou None s'il n'y en a pas."""
        notice = self.coordinator.data
        if notice is None:
            return None
        return (notice.title or notice.text)[:MAX_STATE_LENGTH]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """L'avis au complet."""
        notice = self.coordinator.data
        return {
            "texte": notice.text if notice else None,
            "couleur": notice.color if notice else None,
            "stationnement": notice.is_parking if notice else False,
        }
