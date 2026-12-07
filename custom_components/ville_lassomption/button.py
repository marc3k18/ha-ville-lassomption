"""Bouton : relire toutes les sources de la Ville tout de suite."""

from __future__ import annotations

from typing import Any

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import SourceCoordinator, VilleLAssomptionConfigEntry, VilleLAssomptionData
from .entity import VilleLAssomptionDiagnosticEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VilleLAssomptionConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Ajoute le bouton, s'il y a au moins une source à lire."""
    if entry.runtime_data.sources:
        async_add_entities([ReadNowButton(entry.runtime_data)])


class ReadNowButton(VilleLAssomptionDiagnosticEntity[SourceCoordinator[Any]], ButtonEntity):
    """Relit toutes les sources sans attendre la prochaine lecture."""

    def __init__(self, data: VilleLAssomptionData) -> None:
        """Prépare le bouton."""
        super().__init__(data.sources[0], "lire_maintenant")
        self._data = data

    async def async_press(self) -> None:
        """Relit chaque source maintenant."""
        for source in self._data.sources:
            await source.async_refresh()
