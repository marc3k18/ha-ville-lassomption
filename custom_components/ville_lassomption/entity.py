"""Entités de base."""

from __future__ import annotations

from typing import Any

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import BASE_URL, DOMAIN, NAME
from .coordinator import SourceCoordinator, VilleLAssomptionConfigEntry


def device_info(entry: VilleLAssomptionConfigEntry, device: str | None) -> DeviceInfo:
    """L'appareil Ville de L'Assomption (technique), ou l'appareil d'un groupe relié à lui."""
    if device is None:
        return main_device_info(entry)
    return DeviceInfo(
        manufacturer=NAME,
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=BASE_URL,
        identifiers={(DOMAIN, f"{entry.entry_id}_{device}")},
        translation_key=device,
        via_device_id=entry.runtime_data.main_device_id,
    )


def main_device_fields(entry: VilleLAssomptionConfigEntry) -> dict[str, Any]:
    """Les champs de l'appareil technique Ville de L'Assomption."""
    return {
        "manufacturer": NAME,
        "entry_type": DeviceEntryType.SERVICE,
        "configuration_url": BASE_URL,
        "identifiers": {(DOMAIN, entry.entry_id)},
        "name": NAME,
        "model": "Site web",
    }


def main_device_info(entry: VilleLAssomptionConfigEntry) -> DeviceInfo:
    """L'appareil technique Ville de L'Assomption."""
    return DeviceInfo(**main_device_fields(entry))


def _describe(
    entity: Entity, entry: VilleLAssomptionConfigEntry, key: str, translation_key: str, device: str | None
) -> None:
    """Identifiant, nom traduit et appareil communs à toutes les entités."""
    entry.runtime_data.entity_keys.add(key)
    entry.runtime_data.device_keys.add(device)
    entity._attr_unique_id = f"{entry.entry_id}_{key}"
    entity._attr_translation_key = translation_key
    entity._attr_device_info = device_info(entry, device)


class VilleLAssomptionEntity[C: SourceCoordinator[Any]](CoordinatorEntity[C]):
    """Une entité du service Ville de L'Assomption, liée à une source lue."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: C, key: str, translation_key: str | None = None, *, device: str | None = None
    ) -> None:
        """Prépare l'entité. Sans appareil, elle va dans l'appareil technique Ville de L'Assomption."""
        super().__init__(coordinator)
        _describe(self, coordinator.config_entry, key, translation_key or key, device)


class VilleLAssomptionStaticEntity(Entity):
    """Une entité qui ne lit rien sur le site (règle fixe de la Ville)."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        entry: VilleLAssomptionConfigEntry,
        key: str,
        device: str | None,
        translation_key: str | None = None,
    ) -> None:
        """Prépare l'entité."""
        _describe(self, entry, key, translation_key or key, device)


class VilleLAssomptionDiagnosticEntity[C: SourceCoordinator[Any]](VilleLAssomptionEntity[C]):
    """Entité de diagnostic : reste disponible même quand la source ne répond pas."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        """Toujours disponible, pour montrer pourquoi la lecture échoue."""
        return True


class KeptDataEntity[C: SourceCoordinator[Any]](VilleLAssomptionEntity[C]):
    """Garde les dernières données lues quand une lecture échoue (calendrier, nouvelles)."""

    @property
    def available(self) -> bool:
        """Disponible dès qu'une lecture a réussi."""
        return self.coordinator.data is not None
