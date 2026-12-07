"""Entités de base."""

from __future__ import annotations

from typing import Any

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import BASE_URL, DOMAIN, NAME
from .coordinator import SourceCoordinator, VilleLAssomptionConfigEntry


def _describe(entity: Entity, entry: VilleLAssomptionConfigEntry, key: str, translation_key: str) -> None:
    """Identifiant, nom traduit et appareil communs à toutes les entités."""
    entry.runtime_data.entity_keys.add(key)
    entity._attr_unique_id = f"{entry.entry_id}_{key}"
    entity._attr_translation_key = translation_key
    entity._attr_device_info = DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=NAME,
        manufacturer=NAME,
        model="Site web",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=BASE_URL,
    )


class VilleLAssomptionEntity[C: SourceCoordinator[Any]](CoordinatorEntity[C]):
    """Une entité du service Ville de L'Assomption, liée à une source lue."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: C, key: str, translation_key: str | None = None) -> None:
        """Prépare l'entité."""
        super().__init__(coordinator)
        _describe(self, coordinator.config_entry, key, translation_key or key)


class VilleLAssomptionStaticEntity(Entity):
    """Une entité qui ne lit rien sur le site (règle fixe de la Ville)."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: VilleLAssomptionConfigEntry, key: str) -> None:
        """Prépare l'entité."""
        _describe(self, entry, key, key)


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
