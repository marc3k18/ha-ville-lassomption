"""Entités de base."""

from __future__ import annotations

from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import BASE_URL, DOMAIN, NAME
from .coordinator import VilleLAssomptionCoordinator


class VilleLAssomptionEntity(CoordinatorEntity[VilleLAssomptionCoordinator]):
    """Une entité du service Ville de L'Assomption."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: VilleLAssomptionCoordinator, key: str) -> None:
        """Prépare l'entité."""
        super().__init__(coordinator)
        entry_id = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry_id)},
            name=NAME,
            manufacturer=NAME,
            model="Site web",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=BASE_URL,
        )


class VilleLAssomptionDiagnosticEntity(VilleLAssomptionEntity):
    """Entité de diagnostic : reste disponible même quand le site ne répond pas."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self) -> bool:
        """Toujours disponible, pour montrer pourquoi la lecture échoue."""
        return True
