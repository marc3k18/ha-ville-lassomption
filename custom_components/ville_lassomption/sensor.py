"""Capteurs : stationnement de nuit, avis de la page d'accueil et diagnostic des lectures."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import PARKING_PAGE_URL, RESULTS
from .coordinator import VilleLAssomptionConfigEntry, VilleLAssomptionCoordinator
from .entity import VilleLAssomptionDiagnosticEntity, VilleLAssomptionEntity
from .parser import STATUS_ALLOWED, STATUS_FORBIDDEN

PARALLEL_UPDATES = 0
MAX_STATE_LENGTH = 255


@dataclass(frozen=True, kw_only=True)
class DiagnosticSensorDescription(SensorEntityDescription):
    """Un capteur de diagnostic et la façon de lire sa valeur."""

    value_fn: Callable[[VilleLAssomptionCoordinator], str | int | datetime | None]


DIAGNOSTIC_SENSORS: tuple[DiagnosticSensorDescription, ...] = (
    DiagnosticSensorDescription(
        key="derniere_lecture",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: c.last_attempt,
    ),
    DiagnosticSensorDescription(
        key="derniere_lecture_reussie",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: c.last_success,
    ),
    DiagnosticSensorDescription(
        key="prochaine_lecture",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: c.next_attempt,
    ),
    DiagnosticSensorDescription(
        key="resultat_lecture",
        device_class=SensorDeviceClass.ENUM,
        options=RESULTS,
        value_fn=lambda c: c.last_reading.result if c.last_reading else None,
    ),
    DiagnosticSensorDescription(
        key="code_http",
        value_fn=lambda c: c.last_reading.http_status if c.last_reading else None,
    ),
    DiagnosticSensorDescription(
        key="duree_lecture",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        entity_registry_enabled_default=False,
        value_fn=lambda c: c.last_reading.duration_ms if c.last_reading else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VilleLAssomptionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute les capteurs."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = [ParkingSensor(coordinator), NoticeSensor(coordinator)]
    entities.extend(DiagnosticSensor(coordinator, description) for description in DIAGNOSTIC_SENSORS)
    async_add_entities(entities)


def parking_attributes(coordinator: VilleLAssomptionCoordinator) -> dict[str, Any]:
    """Attributs communs aux entités de stationnement."""
    state = coordinator.parking
    return {
        "pourquoi": state.reason,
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


class DiagnosticSensor(VilleLAssomptionDiagnosticEntity, SensorEntity):
    """Un détail de la dernière lecture du site."""

    entity_description: DiagnosticSensorDescription

    def __init__(
        self, coordinator: VilleLAssomptionCoordinator, description: DiagnosticSensorDescription
    ) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> str | int | datetime | None:
        """Valeur lue dans le coordinateur."""
        return self.entity_description.value_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Le message d'erreur, sur le capteur du résultat seulement."""
        if self.entity_description.key != "resultat_lecture":
            return None
        reading = self.coordinator.last_reading
        return {"erreur": reading.error if reading else None}
