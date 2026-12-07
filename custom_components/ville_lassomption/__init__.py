"""Intégration Ville de L'Assomption."""

from __future__ import annotations

from datetime import datetime

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change

from .api import VilleLAssomptionClient
from .coordinator import VilleLAssomptionConfigEntry, VilleLAssomptionCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: VilleLAssomptionConfigEntry) -> bool:
    """Mise en place à partir d'une entrée de configuration."""
    client = VilleLAssomptionClient(async_get_clientsession(hass))
    coordinator = VilleLAssomptionCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    @callback
    def _night_changed(_now: datetime) -> None:
        """À minuit et à 6 h, la décision change sans nouvelle lecture du site."""
        coordinator.async_update_listeners()

    async def _notice_time(_now: datetime) -> None:
        """À 16 h 30, l'avis du soir est publié : lecture tout de suite."""
        await coordinator.async_request_refresh()

    entry.async_on_unload(async_track_time_change(hass, _night_changed, hour=[0, 6], minute=0, second=1))
    entry.async_on_unload(async_track_time_change(hass, _notice_time, hour=16, minute=31, second=0))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VilleLAssomptionConfigEntry) -> bool:
    """Retire une entrée de configuration."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
