"""Ma propriété : priorité de déneigement, district électoral, zone inondable et valeur au rôle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity

from .city import Property
from .const import (
    ASSESSMENT_MAP_URL,
    DEVICE_PROPERTY,
    DISTRICTS_PAGE_URL,
    FLOOD_MAP_URL,
    SNOW_PRIORITY_MAP_URL,
)
from .coordinator import PropertyCoordinator
from .entity import KeptDataEntity


class PropertyEntity(KeptDataEntity[PropertyCoordinator]):
    """Une entité du groupe Ma propriété."""

    def __init__(self, coordinator: PropertyCoordinator, key: str) -> None:
        """Prépare l'entité."""
        super().__init__(coordinator, key, device=DEVICE_PROPERTY)

    @property
    def found(self) -> Property | None:
        """Ce que les cartes disent de la maison."""
        return self.coordinator.data


class SnowPrioritySensor(PropertyEntity, SensorEntity):
    """Priorité de déneigement de la rue de la maison : 1, 2 ou 3 (1 passe en premier)."""

    def __init__(self, coordinator: PropertyCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "priorite_deneigement")

    @property
    def native_value(self) -> int | None:
        """La priorité."""
        snow = self.found.snow if self.found else None
        return snow.priority if snow else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """La rue trouvée et la carte."""
        snow = self.found.snow if self.found else None
        return {
            "rue": snow.street if snow else None,
            "distance_m": round(snow.distance_m) if snow else None,
            "carte": SNOW_PRIORITY_MAP_URL,
        }


class DistrictSensor(PropertyEntity, SensorEntity):
    """District électoral de la maison, avec le conseiller ou la conseillère en attribut."""

    def __init__(self, coordinator: PropertyCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "district")

    @property
    def native_value(self) -> str | None:
        """Le nom du district."""
        district = self.found.district if self.found else None
        return district.name if district else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Le numéro, l'élu et ses coordonnées publiques."""
        district = self.found.district if self.found else None
        return {
            "numero": district.number if district else None,
            "conseiller": district.councillor if district else None,
            "courriel": district.email if district else None,
            "telephone": district.phone if district else None,
            "page": DISTRICTS_PAGE_URL,
        }


class AssessmentSensor(PropertyEntity, SensorEntity):
    """Valeur de la propriété au rôle d'évaluation en vigueur."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "CAD"
    _attr_suggested_display_precision = 0

    def __init__(self, coordinator: PropertyCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "valeur_role")

    @property
    def native_value(self) -> int | None:
        """La valeur totale (terrain et bâtiment), inconnue si la maison n'a pas sa fiche publique."""
        assessment = self.found.assessment if self.found else None
        return assessment.total if assessment else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Le détail, le rôle précédent et la variation."""
        assessment = self.found.assessment if self.found else None
        return {
            "fiche_publique": assessment.published if assessment else None,
            "numero_civique": assessment.civic if assessment else None,
            "adresse": assessment.address if assessment else None,
            "terrain": assessment.land if assessment else None,
            "batiment": assessment.building if assessment else None,
            "valeur_precedente": assessment.previous_total if assessment else None,
            "variation_pourcent": assessment.variation_pc if assessment else None,
            "carte": ASSESSMENT_MAP_URL,
        }


class FloodZoneBinarySensor(PropertyEntity, BinarySensorEntity):
    """Allumé quand la maison est sur la liste des propriétés en zone inondable de la Ville."""

    def __init__(self, coordinator: PropertyCoordinator) -> None:
        """Prépare le capteur binaire."""
        super().__init__(coordinator, "zone_inondable")

    @property
    def available(self) -> bool:
        """Disponible quand la liste a été lue."""
        return super().available and self.found is not None and self.found.flood is not None

    @property
    def is_on(self) -> bool | None:
        """Vrai si l'adresse est sur la liste, ou un point de la liste à 30 m au plus."""
        flood = self.found.flood if self.found else None
        return flood.in_zone if flood else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """La catégorie de risque et la carte."""
        flood = self.found.flood if self.found else None
        return {
            "risque": flood.risk if flood else None,
            "adresse": flood.address if flood else None,
            "correspondance": flood.match if flood else None,
            "distance_m": round(flood.distance_m) if flood and flood.distance_m is not None else None,
            "carte": FLOOD_MAP_URL,
        }


def property_sensors(coordinator: PropertyCoordinator) -> list[SensorEntity]:
    """Les capteurs du groupe."""
    return [SnowPrioritySensor(coordinator), DistrictSensor(coordinator), AssessmentSensor(coordinator)]
