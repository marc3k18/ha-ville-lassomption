"""Mise en place, entités, diagnostic et diagnostics téléchargeables."""

from datetime import timedelta
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed

from custom_components.ville_lassomption.api import Reading, VilleLAssomptionError
from custom_components.ville_lassomption.const import (
    DOMAIN,
    ISSUE_BAD_ANSWER,
    RESULT_BAD_ANSWER,
    RESULT_NO_NOTICE,
    RESULT_OK,
    RESULT_UNREACHABLE,
)
from custom_components.ville_lassomption.diagnostics import async_get_config_entry_diagnostics
from custom_components.ville_lassomption.parser import Notice

from .conftest import ALLOWED_READING

TONIGHT = "2026-12-06 20:50:00-05:00"
DOWN = VilleLAssomptionError(Reading(RESULT_UNREACHABLE, None, None, 20000, "Délai dépassé"))


def entity_id(hass: HomeAssistant, entry: MockConfigEntry, domain: str, key: str) -> str:
    registry = er.async_get(hass)
    found = registry.async_get_entity_id(domain, DOMAIN, f"{entry.entry_id}_{key}")
    assert found is not None
    return found


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config.async_set_time_zone("America/Toronto")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, delta: timedelta) -> None:
    freezer.tick(delta)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.mark.freeze_time(TONIGHT)
async def test_allowed_tonight(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_read: AsyncMock
) -> None:
    await setup(hass, mock_entry)
    assert mock_entry.state is ConfigEntryState.LOADED

    parking = hass.states.get(entity_id(hass, mock_entry, "sensor", "stationnement_nuit"))
    assert parking.state == "permis"
    assert parking.attributes["pourquoi"] == "Avis de la Ville pour la nuit du 6 au 7 décembre : permis."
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

    # Diagnostic.
    registry = er.async_get(hass)
    for domain, key in [
        ("binary_sensor", "site_joignable"),
        ("button", "lire_maintenant"),
        ("sensor", "derniere_lecture"),
        ("sensor", "resultat_lecture"),
    ]:
        entry = registry.async_get(entity_id(hass, mock_entry, domain, key))
        assert entry.entity_category is EntityCategory.DIAGNOSTIC
    assert hass.states.get(entity_id(hass, mock_entry, "binary_sensor", "site_joignable")).state == STATE_ON
    result = hass.states.get(entity_id(hass, mock_entry, "sensor", "resultat_lecture"))
    assert result.state == "ok"
    assert result.attributes["erreur"] is None
    assert hass.states.get(entity_id(hass, mock_entry, "sensor", "code_http")).state == "200"
    assert hass.states.get(entity_id(hass, mock_entry, "sensor", "derniere_lecture")).state == (
        "2026-12-07T01:50:00+00:00"
    )
    assert hass.states.get(entity_id(hass, mock_entry, "sensor", "derniere_lecture_reussie")).state == (
        "2026-12-07T01:50:00+00:00"
    )
    assert hass.states.get(entity_id(hass, mock_entry, "sensor", "prochaine_lecture")).state == (
        "2026-12-07T02:05:00+00:00"
    )
    duration = registry.async_get(entity_id(hass, mock_entry, "sensor", "duree_lecture"))
    assert duration.disabled_by is er.RegistryEntryDisabler.INTEGRATION

    diag = await async_get_config_entry_diagnostics(hass, mock_entry)
    assert diag["parking"]["status"] == "permis"
    assert diag["parking"]["reason"].startswith("Avis de la Ville")
    assert diag["notice"]["title"] == "Stationnement hivernal - PERMIS"
    assert diag["reading"]["http_status"] == 200
    assert diag["reading"]["raw"] == ALLOWED_READING.raw

    assert await hass.config_entries.async_unload(mock_entry.entry_id)
    assert mock_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.freeze_time(TONIGHT)
async def test_next_morning_and_failure(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_read: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    await setup(hass, mock_entry)
    allowed_id = entity_id(hass, mock_entry, "binary_sensor", "stationnement_nuit_permis")

    # 10 h le lendemain : l'avis de la veille est encore en ligne, la règle d'hiver s'applique.
    await tick(hass, freezer, timedelta(hours=13, minutes=10))
    assert hass.states.get(allowed_id).state == STATE_OFF
    parking = hass.states.get(entity_id(hass, mock_entry, "sensor", "stationnement_nuit"))
    assert parking.state == "interdit"
    assert parking.attributes["source"] == "defaut"
    assert parking.attributes["pourquoi"].startswith("L'avis en ligne vise la nuit du 6 au 7 décembre.")

    # Le site ne répond plus : les entités principales deviennent indisponibles,
    # le diagnostic reste visible et dit pourquoi.
    mock_read.side_effect = DOWN
    await tick(hass, freezer, timedelta(minutes=16))
    assert hass.states.get(allowed_id).state == STATE_UNAVAILABLE
    assert hass.states.get(entity_id(hass, mock_entry, "binary_sensor", "site_joignable")).state == STATE_OFF
    result = hass.states.get(entity_id(hass, mock_entry, "sensor", "resultat_lecture"))
    assert result.state == RESULT_UNREACHABLE
    assert result.attributes["erreur"] == "Délai dépassé"
    assert hass.states.get(entity_id(hass, mock_entry, "sensor", "code_http")).state == STATE_UNKNOWN
    assert hass.states.get(entity_id(hass, mock_entry, "sensor", "derniere_lecture_reussie")).state == (
        "2026-12-07T15:00:00+00:00"
    )


@pytest.mark.freeze_time("2026-12-07 05:59:00-05:00")
async def test_six_am_without_reading(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_read: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """À 6 h, la décision change tout de suite, sans attendre la prochaine lecture."""
    await setup(hass, mock_entry)
    allowed_id = entity_id(hass, mock_entry, "binary_sensor", "stationnement_nuit_permis")
    assert hass.states.get(allowed_id).state == STATE_ON
    calls = mock_read.call_count
    await tick(hass, freezer, timedelta(minutes=1, seconds=1))
    assert hass.states.get(allowed_id).state == STATE_OFF
    assert mock_read.call_count == calls


@pytest.mark.freeze_time("2026-12-07 16:25:00-05:00")
async def test_reads_at_notice_time(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_read: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """À 16 h 31, une lecture est faite sans attendre l'intervalle de 15 minutes."""
    await setup(hass, mock_entry)
    calls = mock_read.call_count
    await tick(hass, freezer, timedelta(minutes=6))
    await tick(hass, freezer, timedelta(seconds=15))
    assert mock_read.call_count == calls + 1


@pytest.mark.freeze_time(TONIGHT)
async def test_read_now_button(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_read: AsyncMock
) -> None:
    await setup(hass, mock_entry)
    calls = mock_read.call_count
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": entity_id(hass, mock_entry, "button", "lire_maintenant")},
        blocking=True,
    )
    assert mock_read.call_count == calls + 1


@pytest.mark.freeze_time(TONIGHT)
async def test_bad_answer_repair_issue(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_read: AsyncMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    await setup(hass, mock_entry)
    issues = ir.async_get(hass)
    mock_read.side_effect = VilleLAssomptionError(
        Reading(RESULT_BAD_ANSWER, None, 200, 100, "Expecting value", "<html>")
    )
    await tick(hass, freezer, timedelta(minutes=16))
    assert issues.async_get_issue(DOMAIN, ISSUE_BAD_ANSWER) is not None
    diag = await async_get_config_entry_diagnostics(hass, mock_entry)
    assert diag["reading"]["result"] == RESULT_BAD_ANSWER
    assert diag["reading"]["raw"] == "<html>"

    mock_read.side_effect = None
    await tick(hass, freezer, timedelta(minutes=16))
    assert issues.async_get_issue(DOMAIN, ISSUE_BAD_ANSWER) is None


@pytest.mark.freeze_time(TONIGHT)
async def test_no_notice(hass: HomeAssistant, mock_entry: MockConfigEntry, mock_read: AsyncMock) -> None:
    mock_read.return_value = Reading(RESULT_NO_NOTICE, None, 200, 90, None, "")
    await setup(hass, mock_entry)
    assert hass.states.get(entity_id(hass, mock_entry, "sensor", "stationnement_nuit")).state == "interdit"
    notice = hass.states.get(entity_id(hass, mock_entry, "sensor", "avis_accueil"))
    assert notice.state == STATE_UNKNOWN
    assert notice.attributes["stationnement"] is False
    result = hass.states.get(entity_id(hass, mock_entry, "sensor", "resultat_lecture"))
    assert result.state == RESULT_NO_NOTICE
    diag = await async_get_config_entry_diagnostics(hass, mock_entry)
    assert diag["notice"] is None
    assert diag["parking"]["notice_night"] is None


async def test_unreadable_notice_blocks_nothing(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_read: AsyncMock
) -> None:
    mock_read.side_effect = DOWN
    await setup(hass, mock_entry)
    assert mock_entry.state is ConfigEntryState.LOADED
    parking = entity_id(hass, mock_entry, "binary_sensor", "stationnement_nuit_permis")
    assert hass.states.get(parking).state == STATE_UNAVAILABLE
    assert hass.states.get(entity_id(hass, mock_entry, "binary_sensor", "site_joignable")).state == STATE_OFF
    assert mock_entry.runtime_data.calendar.data is not None

    # Le stationnement revient à la lecture suivante, sans rechargement.
    mock_read.side_effect = None
    await mock_entry.runtime_data.parking.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(parking).state != STATE_UNAVAILABLE


async def test_undated_notice_after_restart(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_read: AsyncMock, freezer: FrozenDateTimeFactory
) -> None:
    freezer.move_to("2026-12-06 20:00:00-05:00")
    mock_read.return_value = Reading(RESULT_OK, Notice("Stationnement - PERMIS", "Ce soir"), 200, 5)
    await setup(hass, mock_entry)
    assert mock_entry.runtime_data.parking.parking.allowed

    freezer.move_to("2026-12-07 20:00:00-05:00")
    assert await hass.config_entries.async_reload(mock_entry.entry_id)
    await hass.async_block_till_done()
    assert not mock_entry.runtime_data.parking.parking.allowed

    # L'avis est retiré, puis republié : il vaut de nouveau.
    undated = mock_read.return_value
    mock_read.return_value = Reading(RESULT_NO_NOTICE, None, 200, 5)
    await mock_entry.runtime_data.parking.async_refresh()
    mock_read.return_value = undated
    await mock_entry.runtime_data.parking.async_refresh()
    assert mock_entry.runtime_data.parking.parking.allowed
