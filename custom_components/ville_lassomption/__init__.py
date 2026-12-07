"""Intégration Ville de L'Assomption."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import VilleLAssomptionClient
from .coordinator import VilleLAssomptionConfigEntry, VilleLAssomptionCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: VilleLAssomptionConfigEntry) -> bool:
    """Mise en place à partir d'une entrée de configuration."""
    client = VilleLAssomptionClient(async_get_clientsession(hass))
    coordinator = VilleLAssomptionCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VilleLAssomptionConfigEntry) -> bool:
    """Retire une entrée de configuration."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
