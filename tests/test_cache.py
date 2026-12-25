"""Copie locale : démarrer et continuer sans Internet."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import aiohttp
from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.ville_lassomption.api import Reading, VilleLAssomptionClient, VilleLAssomptionError
from custom_components.ville_lassomption.cache import ResponseCache, cache_key
from custom_components.ville_lassomption.const import (
    DOMAIN,
    ISSUE_STALE_CACHE,
    NEWS_URL,
    POPUP_URL,
    RESULT_BAD_ANSWER,
    RESULT_CACHE,
    RESULT_OK,
    RESULT_UNREACHABLE,
)
from custom_components.ville_lassomption.diagnostics import async_get_config_entry_diagnostics

from .conftest import ALERTS, ALLOWED_BODY, ALLOWED_NOTICE, NEW, OK
from .test_api import NEWS_PAGE
from .test_init import entity_id, setup

TONIGHT = "2026-12-06 20:50:00-05:00"


async def cache(hass: HomeAssistant) -> ResponseCache:
    found = ResponseCache(hass, "entree")
    await found.async_load()
    return found


@pytest.mark.freeze_time(TONIGHT)
async def test_notice_from_cache(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    local = await cache(hass)
    client = VilleLAssomptionClient(async_get_clientsession(hass), local)
    aioclient_mock.post(POPUP_URL, text=ALLOWED_BODY)
    assert (await client.async_read()).result == RESULT_OK

    aioclient_mock.clear_requests()
    aioclient_mock.post(POPUP_URL, exc=aiohttp.ClientError("pas de réseau"))
    reading = await client.async_read()
    assert reading.result == RESULT_CACHE
    assert reading.notice == ALLOWED_NOTICE
    assert reading.error == "pas de réseau"
    assert reading.cached_at is not None


async def test_old_notice_is_dropped(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-06 08:00:00-05:00")
    local = await cache(hass)
    client = VilleLAssomptionClient(async_get_clientsession(hass), local)
    aioclient_mock.post(POPUP_URL, text=ALLOWED_BODY)
    await client.async_read()

    freezer.move_to("2026-12-07 20:00:00-05:00")
    aioclient_mock.clear_requests()
    aioclient_mock.post(POPUP_URL, status=503)
    reading = await client.async_read()
    assert reading.result == RESULT_CACHE
    assert reading.notice is None
    assert reading.error == "Code HTTP 503"


async def test_no_copy_still_fails(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    client = VilleLAssomptionClient(async_get_clientsession(hass), await cache(hass))
    aioclient_mock.post(POPUP_URL, exc=TimeoutError())
    with pytest.raises(VilleLAssomptionError) as err:
        await client.async_read()
    assert err.value.reading.result == RESULT_UNREACHABLE


async def test_copy_survives_restart(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, hass_storage: dict
) -> None:
    local = await cache(hass)
    local.put(cache_key("GET", NEWS_URL, None, None), NEWS_PAGE)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, datetime.now(UTC) + timedelta(minutes=1))
    await hass.async_block_till_done()
    assert f"{DOMAIN}.entree.cache" in hass_storage

    again = await cache(hass)
    assert again.get(cache_key("GET", NEWS_URL, None, None))[0] == NEWS_PAGE
    aioclient_mock.get(NEWS_URL, exc=aiohttp.ClientError())
    client = VilleLAssomptionClient(async_get_clientsession(hass), again)
    item, reading = await client.async_read_news()
    assert item.title == "Bonne année"
    assert reading.result == RESULT_CACHE


async def test_unreadable_copy_is_ignored(hass: HomeAssistant, hass_storage: dict) -> None:
    hass_storage[f"{DOMAIN}.entree.cache"] = {
        "version": 1,
        "key": f"{DOMAIN}.entree.cache",
        "data": {"pages": {"a": {"at": "hier", "body": "!!"}, "b": {}}},
    }
    local = await cache(hass)
    assert local.get("a") is None
    assert local.get("b") is None
    assert local.get("c") is None

    hass_storage[f"{DOMAIN}.entree.cache"]["data"] = ["pas", "un", "dict"]
    assert (await cache(hass)).get("a") is None


@pytest.mark.freeze_time(TONIGHT)
async def test_entry_runs_on_copy(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_read: AsyncMock,
) -> None:
    saved = datetime(2026, 12, 3, 12, tzinfo=UTC)
    mock_read.return_value = Reading(RESULT_CACHE, None, None, 20, "Délai dépassé", None, saved)
    await setup(hass, mock_entry)
    assert mock_entry.state is ConfigEntryState.LOADED
    result = hass.states.get(entity_id(hass, mock_entry, "sensor", "resultat_lecture"))
    assert result.state == RESULT_CACHE
    reachable = entity_id(hass, mock_entry, "binary_sensor", "site_joignable")
    assert hass.states.get(reachable).state == STATE_OFF
    assert (
        hass.states.get(entity_id(hass, mock_entry, "sensor", "derniere_lecture_reussie")).state == "unknown"
    )
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, f"{ISSUE_STALE_CACHE}_stationnement") is not None
    diag = await async_get_config_entry_diagnostics(hass, mock_entry)
    assert diag["cached_at"] == saved.isoformat()

    mock_read.return_value = Reading(RESULT_OK, ALLOWED_NOTICE, 200, 20)
    await mock_entry.runtime_data.parking.async_refresh()
    assert issues.async_get_issue(DOMAIN, f"{ISSUE_STALE_CACHE}_stationnement") is None


async def test_remove_entry_deletes_copy(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_read: AsyncMock, hass_storage: dict
) -> None:
    await setup(hass, mock_entry)
    hass_storage[f"{DOMAIN}.{mock_entry.entry_id}.cache"] = {"version": 1, "data": {"pages": {}}}
    assert await hass.config_entries.async_remove(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert f"{DOMAIN}.{mock_entry.entry_id}.cache" not in hass_storage


async def test_bad_page_keeps_copy(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    client = VilleLAssomptionClient(async_get_clientsession(hass), await cache(hass))
    aioclient_mock.get(NEWS_URL, text=NEWS_PAGE)
    await client.async_read_news()

    aioclient_mock.clear_requests()
    aioclient_mock.get(NEWS_URL, text="<html>Site en maintenance</html>")
    with pytest.raises(VilleLAssomptionError) as err:
        await client.async_read_news()
    assert err.value.reading.result == RESULT_BAD_ANSWER

    aioclient_mock.clear_requests()
    aioclient_mock.get(NEWS_URL, exc=aiohttp.ClientError("panne"))
    item, reading = await client.async_read_news()
    assert item.title == "Bonne année"
    assert reading.result == RESULT_CACHE


async def test_new_alert_during_restart(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    await setup(hass, mock_entry)
    assert mock_entry.runtime_data.alerts.new_alerts == []

    mock_sources.alerts.return_value = ([NEW, *ALERTS], OK)
    assert await hass.config_entries.async_reload(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_entry.runtime_data.alerts.new_alerts == [NEW]
    event = hass.states.get(entity_id(hass, mock_entry, "event", "nouvelle_alerte"))
    assert event.attributes["titre"] == NEW.title

    # Déjà signalée : pas une deuxième fois au rechargement suivant.
    assert await hass.config_entries.async_reload(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_entry.runtime_data.alerts.new_alerts == []
