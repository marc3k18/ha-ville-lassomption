"""Intégration Ville de L'Assomption."""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change

from .api import VilleLAssomptionClient, VilleLAssomptionError
from .const import CONF_RINKS, CONF_SECTOR, DOMAIN, ISSUE_NO_SECTOR
from .coordinator import (
    AlertsCoordinator,
    CalendarCoordinator,
    NewsCoordinator,
    RinksCoordinator,
    VilleLAssomptionConfigEntry,
    VilleLAssomptionCoordinator,
    VilleLAssomptionData,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.EVENT,
    Platform.SENSOR,
]


async def _async_sector(
    hass: HomeAssistant, entry: VilleLAssomptionConfigEntry, client: VilleLAssomptionClient
) -> str | None:
    """Secteur de collecte choisi, ou trouvé à partir de l'adresse de la maison."""
    sector = entry.options.get(CONF_SECTOR)
    if sector is None:
        try:
            sector = await client.async_find_sector(hass.config.latitude, hass.config.longitude)
        except VilleLAssomptionError as err:
            _LOGGER.warning("Secteur de collecte introuvable pour le moment : %s", err.reading.error)
        if sector is not None:
            hass.config_entries.async_update_entry(entry, options={**entry.options, CONF_SECTOR: sector})
    if sector is None:
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_NO_SECTOR,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_NO_SECTOR,
        )
    else:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_NO_SECTOR)
    return sector


async def async_setup_entry(hass: HomeAssistant, entry: VilleLAssomptionConfigEntry) -> bool:
    """Mise en place à partir d'une entrée de configuration."""
    client = VilleLAssomptionClient(async_get_clientsession(hass))
    parking = VilleLAssomptionCoordinator(hass, entry, client)
    await parking.async_config_entry_first_refresh()

    sector = await _async_sector(hass, entry, client)
    data = VilleLAssomptionData(
        parking=parking,
        calendar=CalendarCoordinator(hass, entry, client, sector),
        alerts=AlertsCoordinator(hass, entry, client),
        news=NewsCoordinator(hass, entry, client),
        rinks=RinksCoordinator(hass, entry, client) if entry.options.get(CONF_RINKS) else None,
    )
    entry.runtime_data = data

    @callback
    def _night_changed(_now: datetime) -> None:
        """À minuit et à 6 h, la décision change sans nouvelle lecture du site."""
        parking.async_update_listeners()

    @callback
    def _new_day(_now: datetime) -> None:
        """À minuit, « demain » devient « aujourd'hui » pour les collectes."""
        data.calendar.async_update_listeners()

    async def _notice_time(_now: datetime) -> None:
        """À 16 h 30, l'avis du soir est publié : lecture tout de suite."""
        await parking.async_request_refresh()

    entry.async_on_unload(async_track_time_change(hass, _night_changed, hour=[0, 6], minute=0, second=1))
    entry.async_on_unload(async_track_time_change(hass, _new_day, hour=0, minute=0, second=2))
    entry.async_on_unload(async_track_time_change(hass, _notice_time, hour=16, minute=31, second=0))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Les autres sources sont lues après la mise en place : une source en panne ne bloque rien.
    others = [source for source in data.sources if source is not parking]

    async def _read_others() -> None:
        await asyncio.gather(*(source.async_refresh() for source in others))

    entry.async_create_task(hass, _read_others(), "ville_lassomption_sources")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VilleLAssomptionConfigEntry) -> bool:
    """Retire une entrée de configuration."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
