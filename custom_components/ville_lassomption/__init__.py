"""Intégration Ville de L'Assomption."""

from __future__ import annotations

import asyncio
from datetime import datetime
import logging

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change

from .api import VilleLAssomptionClient, VilleLAssomptionError
from .cache import ResponseCache
from .city import COLLECTION_KINDS, KIND_ACTIVITY, KIND_COUNCIL, KIND_TAX_REMINDER, SEASONAL_KINDS
from .const import (
    CITY_CATEGORIES,
    CONF_ALERTS,
    CONF_BEACH,
    CONF_CITY_CALENDARS,
    CONF_CIVIC_PARITY,
    CONF_COLLECTIONS,
    CONF_ECOPARC,
    CONF_LIBRARY,
    CONF_NEWS,
    CONF_PARKING,
    CONF_PROPERTY,
    CONF_PUBLIC_NOTICES,
    CONF_RINKS,
    CONF_SCHOOL_TAX,
    CONF_SEASONAL,
    CONF_SECTOR,
    CONF_TAXES,
    CONF_WATERING,
    DEVICE_RINKS,
    DOMAIN,
    ISSUE_BAD_ANSWER,
    ISSUE_NO_SECTOR,
    LIBRARY_CATEGORIES,
    PARITY_EVEN,
    WATERING_SYSTEMS,
)
from .coordinator import (
    AlertsCoordinator,
    BeachCoordinator,
    CalendarCoordinator,
    CategoriesCoordinator,
    CouncilCoordinator,
    EcoparcCoordinator,
    NewsCoordinator,
    PropertyCoordinator,
    PublicNoticesCoordinator,
    RinksCoordinator,
    SchoolTaxCoordinator,
    TaxesCoordinator,
    VilleLAssomptionConfigEntry,
    VilleLAssomptionCoordinator,
    VilleLAssomptionData,
    WateringRule,
    WinterLotsCoordinator,
    enabled_groups,
)
from .entity import main_device_fields

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.CALENDAR,
    Platform.EVENT,
    Platform.SENSOR,
]
# Les patinoires sont ajoutées à mesure qu'elles apparaissent sur la carte.
RINK_PREFIX = "patinoire_"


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


def _calendar_kinds(groups: frozenset[str]) -> tuple[str, ...]:
    """Les types d'événements du calendrier de la Ville dont on a besoin."""
    kinds: tuple[str, ...] = ()
    if CONF_COLLECTIONS in groups:
        kinds += COLLECTION_KINDS
    if CONF_CITY_CALENDARS in groups:
        kinds += (KIND_COUNCIL, KIND_ACTIVITY)
    if CONF_SEASONAL in groups:
        kinds += SEASONAL_KINDS
    # Deuxième source des échéances de taxes : les rappels du calendrier.
    if CONF_TAXES in groups:
        kinds += (KIND_TAX_REMINDER,)
    return kinds


def _category_keys(groups: frozenset[str]) -> tuple[str, ...]:
    """Les catégories des calendriers de la Ville et de la bibliothèque dont on a besoin."""
    keys: tuple[str, ...] = ()
    if CONF_CITY_CALENDARS in groups:
        keys += tuple(CITY_CATEGORIES)
    if CONF_LIBRARY in groups:
        keys += tuple(LIBRARY_CATEGORIES)
    return keys


@callback
def _remove_old_entities(hass: HomeAssistant, entry: VilleLAssomptionConfigEntry) -> None:
    """Retire les entités et les appareils des groupes désactivés."""
    data = entry.runtime_data
    registry = er.async_get(hass)
    prefix = f"{entry.entry_id}_"
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        key = entity.unique_id.removeprefix(prefix)
        if key in data.entity_keys or (CONF_RINKS in data.groups and key.startswith(RINK_PREFIX)):
            continue
        registry.async_remove(entity.entity_id)

    # Les appareils des groupes désactivés. L'appareil des patinoires apparaît avec la première patinoire.
    devices = dr.async_get(hass)
    wanted = {(DOMAIN, f"{prefix}{key}" if key else entry.entry_id) for key in data.device_keys}
    if CONF_RINKS in data.groups:
        wanted.add((DOMAIN, f"{prefix}{DEVICE_RINKS}"))
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if not device.identifiers & wanted:
            devices.async_update_device(device.id, remove_config_entry_id=entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: VilleLAssomptionConfigEntry) -> bool:
    """Mise en place à partir d'une entrée de configuration."""
    groups = enabled_groups(entry.options)
    cache = ResponseCache(hass, entry.entry_id)
    await cache.async_load()
    client = VilleLAssomptionClient(async_get_clientsession(hass), cache)

    parking = None
    if CONF_PARKING in groups:
        parking = VilleLAssomptionCoordinator(hass, entry, client)
        # Une lecture ratée ne bloque rien : le stationnement est non disponible, le reste fonctionne.
        await parking.async_refresh()
    else:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_BAD_ANSWER)

    calendar = None
    if kinds := _calendar_kinds(groups):
        sector = await _async_sector(hass, entry, client) if CONF_COLLECTIONS in groups else None
        calendar = CalendarCoordinator(hass, entry, client, sector, kinds)
    if CONF_COLLECTIONS not in groups:
        ir.async_delete_issue(hass, DOMAIN, ISSUE_NO_SECTOR)

    data = VilleLAssomptionData(
        parking=parking,
        calendar=calendar,
        alerts=AlertsCoordinator(hass, entry, client) if CONF_ALERTS in groups else None,
        news=NewsCoordinator(hass, entry, client) if CONF_NEWS in groups else None,
        rinks=RinksCoordinator(hass, entry, client) if CONF_RINKS in groups else None,
        taxes=TaxesCoordinator(hass, entry, client, calendar) if CONF_TAXES in groups else None,
        beach=BeachCoordinator(hass, entry, client) if CONF_BEACH in groups else None,
        ecoparc=EcoparcCoordinator(hass, entry, client) if CONF_ECOPARC in groups else None,
        public_notices=(
            PublicNoticesCoordinator(hass, entry, client) if CONF_PUBLIC_NOTICES in groups else None
        ),
        school_tax=SchoolTaxCoordinator(hass, entry, client) if CONF_SCHOOL_TAX in groups else None,
        categories=(
            CategoriesCoordinator(hass, entry, client, keys) if (keys := _category_keys(groups)) else None
        ),
        winter_lots=WinterLotsCoordinator(hass, entry, client) if CONF_PARKING in groups else None,
        my_property=PropertyCoordinator(hass, entry, client) if CONF_PROPERTY in groups else None,
        council=CouncilCoordinator(hass, entry, client) if CONF_CITY_CALENDARS in groups else None,
        groups=groups,
        cache=cache,
    )
    if CONF_WATERING in groups:
        parity = entry.options.get(CONF_CIVIC_PARITY, PARITY_EVEN)
        data.watering = {
            system: WateringRule(parity, system, data.parking, data.news) for system in WATERING_SYSTEMS
        }
    entry.runtime_data = data
    data.main_device_id = (
        dr.async_get(hass).async_get_or_create(config_entry_id=entry.entry_id, **main_device_fields(entry)).id
    )

    @callback
    def _night_changed(_now: datetime) -> None:
        """À minuit et à 6 h, la décision change sans nouvelle lecture du site."""
        if data.parking is not None:
            data.parking.async_update_listeners()

    @callback
    def _new_day(_now: datetime) -> None:
        """À minuit, « demain » devient « aujourd'hui » et les jours restants baissent."""
        for source in (data.calendar, data.taxes, data.school_tax):
            if source is not None:
                source.async_update_listeners()

    async def _notice_time(_now: datetime) -> None:
        """À 16 h 30, l'avis du soir est publié : lecture tout de suite."""
        if data.parking is not None:
            await data.parking.async_request_refresh()

    if parking is not None:
        entry.async_on_unload(async_track_time_change(hass, _night_changed, hour=[0, 6], minute=0, second=1))
        entry.async_on_unload(async_track_time_change(hass, _notice_time, hour=16, minute=31, second=0))
    entry.async_on_unload(async_track_time_change(hass, _new_day, hour=0, minute=0, second=2))
    if data.taxes is not None and data.calendar is not None:
        # Les rappels du calendrier complètent les échéances : les entités des taxes suivent ses lectures.
        entry.async_on_unload(data.calendar.async_add_listener(data.taxes.async_update_listeners))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_old_entities(hass, entry)

    # Les autres sources sont lues après la mise en place : une source en panne ne bloque rien.
    others = [source for source in data.sources if source is not parking]

    async def _read_others() -> None:
        await asyncio.gather(*(source.async_refresh() for source in others))

    if others:
        entry.async_create_task(hass, _read_others(), "ville_lassomption_sources")
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VilleLAssomptionConfigEntry) -> bool:
    """Retire une entrée de configuration."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded and entry.runtime_data.cache is not None:
        await entry.runtime_data.cache.async_save()
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: VilleLAssomptionConfigEntry) -> None:
    """Entrée supprimée : efface sa copie locale."""
    await ResponseCache(hass, entry.entry_id).async_remove()
