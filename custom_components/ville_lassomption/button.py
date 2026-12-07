"""Bouton : lire le site de la Ville tout de suite."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import VilleLAssomptionConfigEntry, VilleLAssomptionCoordinator
from .entity import VilleLAssomptionDiagnosticEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VilleLAssomptionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute le bouton."""
    async_add_entities([ReadNowButton(entry.runtime_data)])


class ReadNowButton(VilleLAssomptionDiagnosticEntity, ButtonEntity):
    """Lit le site de la Ville sans attendre la prochaine lecture."""

    def __init__(self, coordinator: VilleLAssomptionCoordinator) -> None:
        """Prépare le bouton."""
        super().__init__(coordinator, "lire_maintenant")

    async def async_press(self) -> None:
        """Lit le site maintenant."""
        await self.coordinator.async_refresh()
