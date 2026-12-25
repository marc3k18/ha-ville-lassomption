"""Capteurs binaires : stationnement, collectes du jour et du lendemain, alertes près de la maison."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .city import COLLECTION_KINDS, SEASONAL_KINDS, Alert
from .const import (
    CONF_COLLECTIONS,
    CONF_SEASONAL,
    DEVICE_ALERTS,
    DEVICE_BEACH,
    DEVICE_COLLECTION,
    DEVICE_PARKING,
    DEVICE_SEASONAL,
    INFO_TRAVAUX_URL,
    RESULT_CACHE,
)
from .coordinator import (
    AlertsCoordinator,
    BeachCoordinator,
    CalendarCoordinator,
    VilleLAssomptionConfigEntry,
    VilleLAssomptionCoordinator,
)
from .entity import KeptDataEntity, VilleLAssomptionDiagnosticEntity, VilleLAssomptionEntity
from .property import FloodZoneBinarySensor
from .schedules import EcoparcOpenBinarySensor, WateringNowBinarySensor, WateringTodayBinarySensor
from .sensor import beach_attributes, parking_attributes

PARALLEL_UPDATES = 0
TODAY = 0
TOMORROW = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VilleLAssomptionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute les capteurs binaires."""
    data = entry.runtime_data
    entities: list[BinarySensorEntity] = []
    if data.parking is not None:
        entities += [ParkingAllowedBinarySensor(data.parking), SiteReachableBinarySensor(data.parking)]
    if data.alerts is not None:
        entities += [AlertNearBinarySensor(data.alerts), BoilNoticeNearBinarySensor(data.alerts)]
    if data.calendar is not None and CONF_COLLECTIONS in data.groups:
        for kind in COLLECTION_KINDS:
            entities.append(CollectionDayBinarySensor(data.calendar, kind, TODAY))
            entities.append(CollectionDayBinarySensor(data.calendar, kind, TOMORROW))
    if data.calendar is not None and CONF_SEASONAL in data.groups:
        entities.extend(
            CollectionDayBinarySensor(data.calendar, kind, TODAY, f"{kind}_aujourd_hui", DEVICE_SEASONAL)
            for kind in SEASONAL_KINDS
        )
    if data.beach is not None:
        entities.append(BeachSupervisedBinarySensor(data.beach))
    if data.watering is not None:
        for system in data.watering:
            entities += [WateringNowBinarySensor(entry, system), WateringTodayBinarySensor(entry, system)]
    if data.ecoparc is not None:
        entities.append(EcoparcOpenBinarySensor(data.ecoparc))
    if data.my_property is not None:
        entities.append(FloodZoneBinarySensor(data.my_property))
    async_add_entities(entities)


class ParkingAllowedBinarySensor(VilleLAssomptionEntity[VilleLAssomptionCoordinator], BinarySensorEntity):
    """Allumé quand le stationnement de nuit dans la rue est permis."""

    def __init__(self, coordinator: VilleLAssomptionCoordinator) -> None:
        """Prépare le capteur binaire."""
        super().__init__(coordinator, "stationnement_nuit_permis", device=DEVICE_PARKING)

    @property
    def is_on(self) -> bool:
        """Vrai si le stationnement est permis."""
        return self.coordinator.parking.allowed

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Explique pourquoi cet état a été choisi."""
        return parking_attributes(self.coordinator)


class SiteReachableBinarySensor(
    VilleLAssomptionDiagnosticEntity[VilleLAssomptionCoordinator], BinarySensorEntity
):
    """Allumé quand la dernière lecture du site de la Ville a réussi."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY

    def __init__(self, coordinator: VilleLAssomptionCoordinator) -> None:
        """Prépare le capteur binaire."""
        super().__init__(coordinator, "site_joignable")

    @property
    def is_on(self) -> bool:
        """Vrai si le site a répondu à la dernière lecture. La copie locale ne compte pas."""
        reading = self.coordinator.last_reading
        return self.coordinator.last_update_success and reading is not None and reading.result != RESULT_CACHE


class CollectionDayBinarySensor(KeptDataEntity[CalendarCoordinator], BinarySensorEntity):
    """Allumé toute la journée quand une collecte ou un événement saisonnier a lieu ce jour-là."""

    def __init__(
        self,
        coordinator: CalendarCoordinator,
        kind: str,
        offset: int,
        key: str | None = None,
        device: str | None = None,
    ) -> None:
        """Prépare le capteur binaire. Sans clé ni appareil, c'est une collecte."""
        when = "aujourd_hui" if offset == TODAY else "demain"
        super().__init__(
            coordinator,
            key or f"collecte_{kind}_{when}",
            device=device or DEVICE_COLLECTION.format(kind=kind),
        )
        self.kind = kind
        self.offset = offset

    @property
    def available(self) -> bool:
        """Disponible quand le calendrier est lu et le secteur connu."""
        return self.coordinator.has_data_for(self.kind)

    @property
    def _day(self) -> date:
        """Le jour visé."""
        return dt_util.now().date() + timedelta(days=self.offset)

    @property
    def is_on(self) -> bool:
        """Vrai s'il y a une collecte de ce type ce jour-là."""
        return bool(self.coordinator.events_on(self.kind, self._day))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Le titre de la collecte et la date visée."""
        events = self.coordinator.events_on(self.kind, self._day)
        return {
            "date": self._day.isoformat(),
            "titre": events[0].title if events else None,
        }


class AlertNearBinarySensor(VilleLAssomptionEntity[AlertsCoordinator], BinarySensorEntity):
    """Allumé quand une alerte en cours touche la maison ou est proche."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: AlertsCoordinator) -> None:
        """Prépare le capteur binaire."""
        super().__init__(coordinator, "alerte_pres_de_chez_moi", device=DEVICE_ALERTS)

    @property
    def is_on(self) -> bool:
        """Vrai s'il y a au moins une alerte près de la maison."""
        return bool(self.coordinator.near())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Les alertes proches."""
        near = self.coordinator.near()
        return {
            "titre": near[0].title if near else None,
            "texte": near[0].text if near else None,
            "alertes": [alert.title for alert in near],
            "rayon_m": self.coordinator.radius,
            "carte": INFO_TRAVAUX_URL,
        }


class BoilNoticeNearBinarySensor(VilleLAssomptionEntity[AlertsCoordinator], BinarySensorEntity):
    """Allumé quand un avis d'ébullition en vigueur touche la maison ou est proche."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: AlertsCoordinator) -> None:
        """Prépare le capteur binaire."""
        super().__init__(coordinator, "ebullition_pres_de_chez_moi", device=DEVICE_ALERTS)

    def _notices(self) -> list[Alert]:
        """Les avis d'ébullition proches."""
        return [alert for alert in self.coordinator.near() if alert.is_boil_notice]

    @property
    def is_on(self) -> bool:
        """Vrai s'il y a un avis d'ébullition près de la maison."""
        return bool(self._notices())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """L'avis d'ébullition."""
        notices = self._notices()
        return {
            "titre": notices[0].title if notices else None,
            "texte": notices[0].text if notices else None,
            "carte": INFO_TRAVAUX_URL,
        }


class BeachSupervisedBinarySensor(KeptDataEntity[BeachCoordinator], BinarySensorEntity):
    """Allumé quand la baignade est surveillée à la plage du parc Léo-Jacques (en saison)."""

    def __init__(self, coordinator: BeachCoordinator) -> None:
        """Prépare le capteur binaire."""
        super().__init__(coordinator, "plage_surveillee", device=DEVICE_BEACH)

    @property
    def is_on(self) -> bool:
        """Vrai si la Ville indique une surveillance en cours."""
        return self.coordinator.data is not None and self.coordinator.data.supervised

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Ce que la Ville écrit sur la plage."""
        return beach_attributes(self.coordinator)
