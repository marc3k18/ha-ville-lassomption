"""Mise en place, entités et diagnostics."""

from datetime import timedelta
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.ville_lassomption.api import VilleLAssomptionError
from custom_components.ville_lassomption.diagnostics import async_get_config_entry_diagnostics

TONIGHT = "2026-12-06 20:50:00-05:00"


def entity_id(hass: HomeAssistant, entry: MockConfigEntry, domain: str, key: str) -> str:
    registry = er.async_get(hass)
    found = registry.async_get_entity_id(domain, "ville_lassomption", f"{entry.entry_id}_{key}")
    assert found is not None
    return found


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config.async_set_time_zone("America/Toronto")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.freeze_time(TONIGHT)
async def test_allowed_tonight(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_notice: AsyncMock
) -> None:
    await setup(hass, mock_entry)
    assert mock_entry.state is ConfigEntryState.LOADED

    parking = hass.states.get(entity_id(hass, mock_entry, "sensor", "stationnement_nuit"))
    assert parking.state == "permis"
    assert parking.attributes["source"] == "avis"
    assert parking.attributes["nuit"] == "2026-12-06"
    assert parking.attributes["nuit_de_l_avis"] == "2026-12-06"
    assert "DU 6 AU 7" in parking.attributes["avis"]

    allowed = hass.states.get(entity_id(hass, mock_entry, "binary_sensor", "stationnement_nuit_permis"))
    assert allowed.state == STATE_ON

    notice = hass.states.get(entity_id(hass, mock_entry, "sensor", "avis_accueil"))
    assert notice.state == "Stationnement hivernal - PERMIS"
    assert notice.attributes["stationnement"] is True
    assert notice.attributes["couleur"] == "#618d3d"

    diag = await async_get_config_entry_diagnostics(hass, mock_entry)
    assert diag["parking"]["status"] == "permis"
    assert diag["notice"]["title"] == "Stationnement hivernal - PERMIS"

    assert await hass.config_entries.async_unload(mock_entry.entry_id)
    assert mock_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.freeze_time(TONIGHT)
async def test_next_morning_and_failure(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_notice: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    await setup(hass, mock_entry)
    allowed_id = entity_id(hass, mock_entry, "binary_sensor", "stationnement_nuit_permis")

    # 10 h le lendemain : l'avis de la veille est encore en ligne, la règle d'hiver s'applique.
    freezer.tick(timedelta(hours=13, minutes=10))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(allowed_id).state == STATE_OFF
    parking = hass.states.get(entity_id(hass, mock_entry, "sensor", "stationnement_nuit"))
    assert parking.state == "interdit"
    assert parking.attributes["source"] == "defaut"

    mock_notice.side_effect = VilleLAssomptionError("down")
    freezer.tick(timedelta(minutes=16))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(allowed_id).state == STATE_UNAVAILABLE


@pytest.mark.freeze_time(TONIGHT)
async def test_no_notice(hass: HomeAssistant, mock_entry: MockConfigEntry, mock_notice: AsyncMock) -> None:
    mock_notice.return_value = None
    await setup(hass, mock_entry)
    assert hass.states.get(entity_id(hass, mock_entry, "sensor", "stationnement_nuit")).state == "interdit"
    notice = hass.states.get(entity_id(hass, mock_entry, "sensor", "avis_accueil"))
    assert notice.state == STATE_UNKNOWN
    assert notice.attributes["stationnement"] is False
    diag = await async_get_config_entry_diagnostics(hass, mock_entry)
    assert diag["notice"] is None
    assert diag["parking"]["notice_night"] is None


async def test_setup_retry(hass: HomeAssistant, mock_entry: MockConfigEntry, mock_notice: AsyncMock) -> None:
    mock_notice.side_effect = VilleLAssomptionError("down")
    mock_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_entry.state is ConfigEntryState.SETUP_RETRY
