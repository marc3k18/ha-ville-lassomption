"""Collectes, calendriers, alertes, nouvelles, patinoires et secteur de collecte."""

from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ville_lassomption.api import Reading, VilleLAssomptionError
from custom_components.ville_lassomption.const import (
    CONF_MY_CIVIC,
    CONF_RINKS,
    CONF_SECTOR,
    DOMAIN,
    INFO_TRAVAUX_URL,
    ISSUE_NO_SECTOR,
    NAME,
    NEWS_URL,
    RESULT_UNREACHABLE,
)
from custom_components.ville_lassomption.diagnostics import async_get_config_entry_diagnostics

from .conftest import ALERTS, NEAR, NEW, NEW_RINK, OK, RINKS
from .test_init import TONIGHT, entity_id, setup, tick

DOWN = VilleLAssomptionError(Reading(RESULT_UNREACHABLE, None, None, 20000, "Délai dépassé"))

pytestmark = pytest.mark.usefixtures("mock_read")


def state(hass: HomeAssistant, entry: MockConfigEntry, domain: str, key: str) -> Any:
    """L'état d'une entité, par sa clé."""
    return hass.states.get(entity_id(hass, entry, domain, key))


@pytest.mark.freeze_time(TONIGHT)
async def test_collections(
    hass: HomeAssistant, mock_entry: MockConfigEntry, freezer: FrozenDateTimeFactory
) -> None:
    """Dimanche 6 décembre au soir, secteur est."""
    await setup(hass, mock_entry)

    recycling = state(hass, mock_entry, "sensor", "prochaine_collecte_recyclage")
    assert float(recycling.state) == 0
    assert recycling.attributes["date"] == "2026-12-06"
    assert recycling.attributes["jour"] == "dimanche 6 décembre 2026"
    assert recycling.attributes["titre"] == "Collecte des matières recyclables"
    garbage = state(hass, mock_entry, "sensor", "prochaine_collecte_dechets")
    assert float(garbage.state) == 1
    assert garbage.attributes["secteur"] == "est"
    assert garbage.attributes["titre"] == "Collecte des déchets (secteur EST)"
    organic = state(hass, mock_entry, "sensor", "prochaine_collecte_organiques")
    assert organic.state == STATE_UNKNOWN
    assert organic.attributes["date"] is None

    assert state(hass, mock_entry, "binary_sensor", "collecte_recyclage_aujourd_hui").state == STATE_ON
    assert state(hass, mock_entry, "binary_sensor", "collecte_recyclage_demain").state == STATE_OFF
    tomorrow = state(hass, mock_entry, "binary_sensor", "collecte_dechets_demain")
    assert tomorrow.state == STATE_ON
    assert tomorrow.attributes["date"] == "2026-12-07"
    assert tomorrow.attributes["titre"] == "Collecte des déchets (secteur EST)"
    assert state(hass, mock_entry, "binary_sensor", "collecte_dechets_aujourd_hui").state == STATE_OFF
    none = state(hass, mock_entry, "binary_sensor", "collecte_encombrants_demain")
    assert none.state == STATE_OFF
    assert none.attributes["titre"] is None

    # Calendriers : l'événement d'aujourd'hui, sinon le prochain.
    assert state(hass, mock_entry, "calendar", "calendrier_recyclage").state == STATE_ON
    garbage_calendar = state(hass, mock_entry, "calendar", "calendrier_dechets")
    assert garbage_calendar.state == STATE_OFF
    assert garbage_calendar.attributes["message"] == "Collecte des déchets (secteur EST)"
    assert state(hass, mock_entry, "calendar", "calendrier_conseil").attributes["message"] == (
        "Séance ordinaire du conseil"
    )
    assert state(hass, mock_entry, "calendar", "calendrier_organiques").state == STATE_OFF

    calendar_id = entity_id(hass, mock_entry, "calendar", "calendrier_recyclage")
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": calendar_id,
            "start_date_time": "2026-12-07T00:00:00-05:00",
            "end_date_time": "2027-02-01T00:00:00-05:00",
        },
        blocking=True,
        return_response=True,
    )
    events = response[calendar_id]["events"]
    assert [event["start"] for event in events] == ["2027-01-14"]
    assert events[0]["description"].startswith("https://")

    # Après minuit, « demain » devient « aujourd'hui ».
    await tick(hass, freezer, timedelta(hours=3, minutes=10, seconds=5))
    assert state(hass, mock_entry, "binary_sensor", "collecte_dechets_aujourd_hui").state == STATE_ON
    assert state(hass, mock_entry, "binary_sensor", "collecte_recyclage_aujourd_hui").state == STATE_OFF
    assert float(state(hass, mock_entry, "sensor", "prochaine_collecte_recyclage").state) == 38


@pytest.mark.freeze_time(TONIGHT)
async def test_alerts(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_sources: SimpleNamespace,
    freezer: FrozenDateTimeFactory,
) -> None:
    await setup(hass, mock_entry)

    count = state(hass, mock_entry, "sensor", "alertes_en_cours")
    assert count.state == "3"
    assert [alert["titre"] for alert in count.attributes["alertes"]] == [a.title for a in ALERTS[:3]]
    assert count.attributes["pres_de_chez_moi"] == 2
    assert count.attributes["rayon_m"] == 500
    assert count.attributes["carte"] == INFO_TRAVAUX_URL

    latest = state(hass, mock_entry, "sensor", "derniere_alerte")
    assert latest.state == NEAR.title
    assert latest.attributes["texte"] == NEAR.text
    assert latest.attributes["distance_m"] == 120

    near = state(hass, mock_entry, "binary_sensor", "alerte_pres_de_chez_moi")
    assert near.state == STATE_ON
    assert near.attributes["titre"] == NEAR.title
    assert len(near.attributes["alertes"]) == 2
    boil = state(hass, mock_entry, "binary_sensor", "ebullition_pres_de_chez_moi")
    assert boil.state == STATE_ON
    assert boil.attributes["titre"] == "Avis d'ébullition préventive : rue A"

    # À la première lecture, rien n'est « nouveau ».
    event_id = entity_id(hass, mock_entry, "event", "nouvelle_alerte")
    assert hass.states.get(event_id).state == STATE_UNKNOWN

    mock_sources.alerts.return_value = ([NEW, *ALERTS], OK)
    await tick(hass, freezer, timedelta(minutes=16))
    fired = hass.states.get(event_id)
    assert fired.state not in (STATE_UNKNOWN, STATE_UNAVAILABLE)
    assert fired.attributes["event_type"] == "nouvelle_alerte"
    assert fired.attributes["titre"] == NEW.title
    assert fired.attributes["pres_de_chez_moi"] is False
    assert state(hass, mock_entry, "sensor", "derniere_alerte").state == NEW.title

    # Relue sans changement : pas de deuxième déclenchement.
    await tick(hass, freezer, timedelta(minutes=16))
    assert hass.states.get(event_id).state == fired.state

    # Plus aucune alerte.
    mock_sources.alerts.return_value = ([], OK)
    await tick(hass, freezer, timedelta(minutes=16))
    assert state(hass, mock_entry, "sensor", "alertes_en_cours").state == "0"
    latest = state(hass, mock_entry, "sensor", "derniere_alerte")
    assert latest.state == STATE_UNKNOWN
    assert latest.attributes["texte"] is None
    assert state(hass, mock_entry, "binary_sensor", "alerte_pres_de_chez_moi").state == STATE_OFF
    boil = state(hass, mock_entry, "binary_sensor", "ebullition_pres_de_chez_moi")
    assert boil.state == STATE_OFF
    assert boil.attributes["titre"] is None

    # La carte ne répond plus : alertes indisponibles, diagnostic visible.
    mock_sources.alerts.side_effect = DOWN
    await tick(hass, freezer, timedelta(minutes=16))
    assert state(hass, mock_entry, "sensor", "alertes_en_cours").state == STATE_UNAVAILABLE
    result = state(hass, mock_entry, "sensor", "resultat_lecture_alertes")
    assert result.state == RESULT_UNREACHABLE
    assert result.attributes["erreur"] == "Délai dépassé"
    assert result.attributes["code_http"] is None
    assert result.attributes["duree_ms"] == 20000
    assert state(hass, mock_entry, "sensor", "derniere_lecture_alertes").state != STATE_UNKNOWN


@pytest.mark.freeze_time(TONIGHT)
async def test_news(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_sources: SimpleNamespace,
    freezer: FrozenDateTimeFactory,
) -> None:
    await setup(hass, mock_entry)
    news = state(hass, mock_entry, "sensor", "derniere_nouvelle")
    assert news.state == "Offre d'emploi"
    assert news.attributes["texte"] == "Premier paragraphe.\n\nDeuxième."
    assert news.attributes["date"] == "2026-12-02"
    assert news.attributes["lien"] == NEWS_URL
    assert state(hass, mock_entry, "sensor", "resultat_lecture_nouvelles").state == "ok"

    # Une lecture ratée garde la dernière nouvelle.
    mock_sources.news.side_effect = DOWN
    await tick(hass, freezer, timedelta(hours=1, minutes=1))
    assert state(hass, mock_entry, "sensor", "derniere_nouvelle").state == "Offre d'emploi"
    assert state(hass, mock_entry, "sensor", "resultat_lecture_nouvelles").state == RESULT_UNREACHABLE


@pytest.mark.freeze_time(TONIGHT)
async def test_sources_down_at_start(hass: HomeAssistant, mock_sources: SimpleNamespace) -> None:
    """Les autres sources en panne ne bloquent pas la mise en place."""
    entry = MockConfigEntry(
        domain=DOMAIN, title=NAME, data={}, unique_id=DOMAIN, options={CONF_SECTOR: "est", CONF_RINKS: True}
    )
    for mock in (mock_sources.calendar, mock_sources.alerts, mock_sources.news, mock_sources.rinks):
        mock.side_effect = DOWN
    await setup(hass, entry)
    mock_sources.sector.assert_not_called()
    assert state(hass, entry, "binary_sensor", "stationnement_nuit_permis").state == STATE_ON
    assert state(hass, entry, "calendar", "calendrier_recyclage").state == STATE_UNAVAILABLE
    assert state(hass, entry, "sensor", "prochaine_collecte_recyclage").state == STATE_UNAVAILABLE
    assert state(hass, entry, "binary_sensor", "collecte_recyclage_demain").state == STATE_UNAVAILABLE
    assert state(hass, entry, "sensor", "derniere_nouvelle").state == STATE_UNAVAILABLE
    assert state(hass, entry, "event", "nouvelle_alerte").state == STATE_UNAVAILABLE
    assert state(hass, entry, "sensor", "resultat_lecture_calendrier").state == RESULT_UNREACHABLE

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["calendar"] is None
    assert diag["news"] is None
    assert diag["alerts"] == []
    assert diag["sources"]["patinoires"]["reading"]["result"] == RESULT_UNREACHABLE


@pytest.mark.freeze_time(TONIGHT)
@pytest.mark.parametrize("found", [None, DOWN])
async def test_sector_unknown(
    hass: HomeAssistant,
    mock_entry: MockConfigEntry,
    mock_sources: SimpleNamespace,
    found: object,
) -> None:
    """Sans secteur, les collectes par secteur sont indisponibles et une réparation le dit."""
    if isinstance(found, Exception):
        mock_sources.sector.side_effect = found
    else:
        mock_sources.sector.return_value = found
    await setup(hass, mock_entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NO_SECTOR) is not None
    assert CONF_SECTOR not in mock_entry.options
    assert state(hass, mock_entry, "sensor", "prochaine_collecte_dechets").state == STATE_UNAVAILABLE
    assert state(hass, mock_entry, "binary_sensor", "collecte_encombrants_demain").state == STATE_UNAVAILABLE
    assert state(hass, mock_entry, "calendar", "calendrier_dechets").state == STATE_UNAVAILABLE
    # Les collectes pour toute la ville restent connues.
    assert float(state(hass, mock_entry, "sensor", "prochaine_collecte_recyclage").state) == 0


@pytest.mark.freeze_time(TONIGHT)
async def test_rinks(
    hass: HomeAssistant, mock_sources: SimpleNamespace, freezer: FrozenDateTimeFactory
) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=NAME,
        data={},
        unique_id=DOMAIN,
        options={CONF_SECTOR: "est", CONF_RINKS: True, CONF_MY_CIVIC: 63},
    )
    await setup(hass, entry)
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NO_SECTOR) is None

    open_rink = state(hass, entry, "sensor", "patinoire_1_1")
    assert open_rink.state == "ouverte"
    assert open_rink.name.endswith("Parc Laurentien")
    assert open_rink.attributes["glace"] == "Bonne"
    assert open_rink.attributes["horaire_patin"] == "10 h à 21 h"
    assert state(hass, entry, "sensor", "patinoire_2_4").state == "fermee"
    assert state(hass, entry, "sensor", "resultat_lecture_patinoires").state == "ok"

    # Une patinoire ajoutée sur la carte, une autre retirée.
    mock_sources.rinks.return_value = ([RINKS[0], NEW_RINK], OK)
    await tick(hass, freezer, timedelta(minutes=31))
    assert state(hass, entry, "sensor", "patinoire_3_7").state == "ouverte_passable"
    gone = state(hass, entry, "sensor", "patinoire_2_4")
    assert gone.state == STATE_UNAVAILABLE

    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert set(diag["sources"]) == {
        "stationnement",
        "calendrier",
        "alertes",
        "nouvelles",
        "patinoires",
        "taxes",
        "categories",
        "avis_publics",
        "stationnements_hiver",
        "seances_conseil",
    }
    assert diag["groups"] == [
        "alertes",
        "avis_publics",
        "collectes",
        "conseil_activites",
        "evenements_saisonniers",
        "nouvelles",
        "patinoires",
        "stationnement",
        "taxes",
    ]
    # Les 3 dates de la page, plus le 4e versement trouvé dans le calendrier.
    assert len(diag["taxes"]) == 4
    assert len(diag["public_notices"]) == 2
    assert diag["school_tax"] is None
    assert diag["sector"] == "est"
    assert diag["calendar"] == {"first_month": "2026-11-01", "last_month": "2027-12-01", "events": 11}
    assert len(diag["alerts"]) == 4
    assert diag["news"]["title"] == "Offre d'emploi"
    # Rien qui permette de retrouver la maison : numéro civique et distance des alertes masqués.
    assert diag["options"] == {CONF_SECTOR: "est", CONF_RINKS: True, CONF_MY_CIVIC: "**REDACTED**"}
    for alert in diag["alerts"]:
        assert alert["distance_m"] == "**REDACTED**"
        assert alert["in_zone"] == "**REDACTED**"
        assert alert["title"]


@pytest.mark.freeze_time(TONIGHT)
async def test_read_now_reads_every_source(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    await setup(hass, mock_entry)
    calls = mock_sources.calendar.call_count
    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": entity_id(hass, mock_entry, "button", "lire_maintenant")},
        blocking=True,
    )
    assert mock_sources.calendar.call_count == calls + 1
    assert mock_sources.news.call_count == 2
    assert mock_sources.rinks.call_count == 0
