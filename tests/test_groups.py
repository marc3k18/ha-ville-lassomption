"""Groupes activés dans les options, taxes municipales et licence pour chien."""

from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er, issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ville_lassomption.api import Reading, VilleLAssomptionError
from custom_components.ville_lassomption.const import (
    CONF_ALERTS,
    CONF_CITY_CALENDARS,
    CONF_COLLECTIONS,
    CONF_DOG_LICENCE,
    CONF_NEWS,
    CONF_PARKING,
    CONF_RINKS,
    CONF_SECTOR,
    DOMAIN,
    GROUP_DEFAULTS,
    ISSUE_BAD_ANSWER,
    ISSUE_NO_SECTOR,
    NAME,
    RESULT_UNREACHABLE,
)
from custom_components.ville_lassomption.diagnostics import async_get_config_entry_diagnostics

from .conftest import TAXES_PAGE
from .test_init import TONIGHT, entity_id, setup, tick

DOWN = VilleLAssomptionError(Reading(RESULT_UNREACHABLE, None, None, 20000, "Délai dépassé"))
ALL_OFF = dict.fromkeys(GROUP_DEFAULTS, False)


def make_entry(**options: Any) -> MockConfigEntry:
    """Une entrée avec ces options."""
    return MockConfigEntry(domain=DOMAIN, title=NAME, data={}, unique_id=DOMAIN, options=options)


def state(hass: HomeAssistant, entry: MockConfigEntry, domain: str, key: str) -> Any:
    """L'état d'une entité, par sa clé."""
    return hass.states.get(entity_id(hass, entry, domain, key))


def keys(hass: HomeAssistant, entry: MockConfigEntry) -> set[str]:
    """Les clés des entités de l'entrée dans le registre."""
    prefix = f"{entry.entry_id}_"
    return {
        e.unique_id.removeprefix(prefix)
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    }


async def events(hass: HomeAssistant, calendar_id: str, start: str, end: str) -> list[dict[str, Any]]:
    """Les événements d'un calendrier entre deux moments."""
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": calendar_id, "start_date_time": start, "end_date_time": end},
        blocking=True,
        return_response=True,
    )
    return response[calendar_id]["events"]


@pytest.mark.freeze_time(TONIGHT)
async def test_taxes(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry(**{CONF_SECTOR: "est"})
    await setup(hass, entry)

    payment = state(hass, entry, "sensor", "prochain_versement_taxes")
    assert float(payment.state) == 80
    assert payment.attributes["date"] == "2027-02-24"
    assert payment.attributes["jour"] == "mercredi 24 février 2027"
    assert payment.attributes["titre"] == "Taxes municipales : 1er versement"
    assert payment.attributes["page"] == TAXES_PAGE

    calendar_id = entity_id(hass, entry, "calendar", "calendrier_taxes")
    assert hass.states.get(calendar_id).attributes["message"] == "Taxes municipales : envoi des comptes"
    found = await events(hass, calendar_id, "2027-01-01T00:00:00-05:00", "2027-03-01T00:00:00-05:00")
    assert [event["start"] for event in found] == ["2027-01-22", "2027-02-24"]
    assert state(hass, entry, "sensor", "resultat_lecture_taxes").state == "ok"

    # Page des taxes injoignable : les dates déjà lues restent.
    mock_sources.taxes.side_effect = DOWN
    await tick(hass, freezer, timedelta(hours=13))
    assert state(hass, entry, "sensor", "resultat_lecture_taxes").state == "injoignable"
    assert state(hass, entry, "sensor", "prochain_versement_taxes").state != STATE_UNAVAILABLE

    # Tous les versements passés : rien à annoncer.
    mock_sources.taxes.side_effect = None
    mock_sources.taxes.return_value = ([], mock_sources.taxes.return_value[1])
    await tick(hass, freezer, timedelta(hours=13))
    assert state(hass, entry, "sensor", "prochain_versement_taxes").state == "unknown"
    assert state(hass, entry, "sensor", "prochain_versement_taxes").attributes["date"] is None
    assert hass.states.get(calendar_id).state == "off"


@pytest.mark.freeze_time(TONIGHT)
async def test_dog_licence(hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace) -> None:
    entry = make_entry(**{CONF_SECTOR: "est", CONF_DOG_LICENCE: True})
    await setup(hass, entry)

    calendar_id = entity_id(hass, entry, "calendar", "calendrier_licence_chien")
    calendar = hass.states.get(calendar_id)
    assert calendar.attributes["message"] == "Licence pour chien : renouvellement"
    assert calendar.attributes["start_time"].startswith("2027-01-01")
    found = await events(hass, calendar_id, "2026-01-01T00:00:00-05:00", "2028-12-31T00:00:00-05:00")
    assert [event["start"] for event in found] == [
        "2026-01-01",
        "2026-02-28",
        "2027-01-01",
        "2027-02-28",
        "2028-01-01",
        "2028-02-29",
    ]
    assert found[1]["summary"] == "Licence pour chien : dernier jour au prix normal"


@pytest.mark.freeze_time(TONIGHT)
async def test_everything_off(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    """Rien d'activé (sauf le rappel fixe) : aucune lecture du site."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        ISSUE_BAD_ANSWER,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="x",
    )
    ir.async_create_issue(
        hass,
        DOMAIN,
        ISSUE_NO_SECTOR,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="x",
    )
    entry = make_entry(**{**ALL_OFF, CONF_DOG_LICENCE: True})
    await setup(hass, entry)

    assert keys(hass, entry) == {"calendrier_licence_chien"}
    assert mock_read.call_count == 0
    for source in vars(mock_sources).values():
        assert source.call_count == 0
    issues = ir.async_get(hass)
    assert issues.async_get_issue(DOMAIN, ISSUE_BAD_ANSWER) is None
    assert issues.async_get_issue(DOMAIN, ISSUE_NO_SECTOR) is None
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["groups"] == ["licence_chien"]
    assert diag["sources"] == {}
    assert diag["sector"] is None
    assert diag["alerts"] is None
    assert diag["taxes"] is None
    assert "parking" not in diag


@pytest.mark.freeze_time(TONIGHT)
async def test_city_calendars_without_collections(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    entry = make_entry(**{**ALL_OFF, CONF_CITY_CALENDARS: True})
    await setup(hass, entry)

    assert mock_sources.sector.call_count == 0
    assert mock_read.call_count == 0
    assert keys(hass, entry) == {
        "calendrier_conseil",
        "calendrier_activites",
        "derniere_lecture_calendrier",
        "resultat_lecture_calendrier",
        "lire_maintenant",
    }
    council = state(hass, entry, "calendar", "calendrier_conseil")
    assert council.attributes["message"] == "Séance ordinaire du conseil"


@pytest.mark.freeze_time(TONIGHT)
async def test_without_parking(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    """Sans le stationnement, le reste marche et le bouton relit les autres sources."""
    entry = make_entry(**{CONF_SECTOR: "est", CONF_PARKING: False})
    await setup(hass, entry)
    assert mock_read.call_count == 0
    assert "stationnement_nuit" not in keys(hass, entry)
    assert "derniere_lecture" not in keys(hass, entry)

    calls = mock_sources.news.call_count
    await hass.services.async_call(
        "button", "press", {"entity_id": entity_id(hass, entry, "button", "lire_maintenant")}, blocking=True
    )
    assert mock_sources.news.call_count == calls + 1
    assert mock_read.call_count == 0


@pytest.mark.freeze_time(TONIGHT)
async def test_disabled_groups_are_removed(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    entry = make_entry(**{CONF_SECTOR: "est", CONF_RINKS: True})
    await setup(hass, entry)
    before = keys(hass, entry)
    assert {"derniere_alerte", "nouvelle_alerte", "derniere_nouvelle", "patinoire_1_1"} <= before

    hass.config_entries.async_update_entry(
        entry,
        options={**entry.options, CONF_ALERTS: False, CONF_NEWS: False, CONF_COLLECTIONS: False},
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()

    after = keys(hass, entry)
    assert not {key for key in after if "alerte" in key or "nouvelle" in key or "collecte" in key}
    assert "calendrier_dechets" not in after
    # Les patinoires, ajoutées à mesure, restent.
    assert {"patinoire_1_1", "patinoire_2_4", "calendrier_conseil", "stationnement_nuit"} <= after
    # Le secteur n'est plus cherché ni demandé.
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NO_SECTOR) is None
