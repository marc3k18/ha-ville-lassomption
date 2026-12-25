"""Calendriers par catégorie, arrosage, écoparc, compteur d'eau et résumé du jour."""

from datetime import date, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_OFF, STATE_ON
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
import pytest

from custom_components.ville_lassomption.api import CalendarData
from custom_components.ville_lassomption.city import CityEvent, NewsItem
from custom_components.ville_lassomption.const import (
    CONF_CIVIC_PARITY,
    CONF_DOG_LICENCE,
    CONF_ECOPARC,
    CONF_LIBRARY,
    CONF_SECTOR,
    CONF_WATER_METER,
    CONF_WATERING,
    DOMAIN,
)
from custom_components.ville_lassomption.summary import daily_summary

from .conftest import OK
from .test_groups import ALL_OFF, events, keys, make_entry, state
from .test_init import TONIGHT, entity_id, setup, tick

EVERYTHING = {
    CONF_SECTOR: "est",
    CONF_LIBRARY: True,
    CONF_WATERING: True,
    CONF_ECOPARC: True,
    CONF_WATER_METER: True,
    CONF_DOG_LICENCE: True,
}
SUMMER = "2027-06-02 20:00:00-04:00"


@pytest.mark.freeze_time(TONIGHT)
async def test_categories(hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace) -> None:
    entry = make_entry(**EVERYTHING)
    await setup(hass, entry)

    assert mock_sources.categories.call_args.args[1] == (
        "sport_loisirs",
        "culturel",
        "cour_municipale",
        "autres",
        "biblio_ados",
        "biblio_adultes",
        "biblio_jeunes",
        "biblio_bibliotheque",
        "biblio_expositions",
    )
    culture = state(hass, entry, "calendar", "calendrier_culturel")
    assert culture.attributes["message"] == "Spectacle - Noël ensemble"
    library = entity_id(hass, entry, "calendar", "calendrier_biblio_bibliotheque")
    found = await events(hass, library, "2026-12-01T00:00:00-05:00", "2027-01-01T00:00:00-05:00")
    assert [event["summary"] for event in found] == ["Créez à la succursale Gareau"]
    # Une catégorie vide n'a pas d'événement.
    assert state(hass, entry, "calendar", "calendrier_sport_loisirs").state == STATE_OFF

    devices = dr.async_get(hass)
    device = devices.async_get_device_by_identifier(
        (DOMAIN, f"{entry.entry_id}_bibliotheque"), entry.entry_id
    )
    assert device is not None
    main = devices.async_get_device_by_identifier((DOMAIN, entry.entry_id), entry.entry_id)
    assert device.via_device_id == main.id


@pytest.mark.freeze_time(TONIGHT)
async def test_watering_off_season(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    entry = make_entry(**{**ALL_OFF, CONF_WATERING: True})
    await setup(hass, entry)

    now = state(hass, entry, "binary_sensor", "arrosage_boyau_permis_maintenant")
    assert now.state == STATE_OFF
    assert now.attributes["pourquoi"].startswith("Hors saison")
    assert now.attributes["numero_civique"] == "pair"
    assert state(hass, entry, "binary_sensor", "arrosage_boyau_permis_aujourd_hui").state == STATE_OFF
    next_period = state(hass, entry, "sensor", "arrosage_boyau_prochaine_periode")
    assert next_period.state == "2027-05-02T10:00:00+00:00"
    calendar = entity_id(hass, entry, "calendar", "arrosage_boyau_calendrier")
    found = await events(hass, calendar, "2027-05-01T00:00:00-04:00", "2027-05-03T00:00:00-04:00")
    assert [event["start"] for event in found] == ["2027-05-02T06:00:00-04:00", "2027-05-02T19:00:00-04:00"]


@pytest.mark.freeze_time(SUMMER)
async def test_watering_in_season(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry(**{**ALL_OFF, CONF_WATERING: True, CONF_CIVIC_PARITY: "pair"})
    await setup(hass, entry)

    now = state(hass, entry, "binary_sensor", "arrosage_boyau_permis_maintenant")
    assert now.state == STATE_ON
    assert now.attributes["pourquoi"] == "Arrosage permis jusqu'à 22 h."
    assert state(hass, entry, "binary_sensor", "arrosage_boyau_permis_aujourd_hui").state == STATE_ON
    calendar = state(hass, entry, "calendar", "arrosage_boyau_calendrier")
    assert calendar.state == STATE_ON

    # À 22 h, la période finit.
    await tick(hass, freezer, timedelta(hours=2, seconds=1))
    now = state(hass, entry, "binary_sensor", "arrosage_boyau_permis_maintenant")
    assert now.state == STATE_OFF
    assert "hors des heures permises" in now.attributes["pourquoi"]
    # Les gicleurs, eux, arrosent de 22 h à minuit.
    sprinklers = state(hass, entry, "binary_sensor", "arrosage_gicleurs_permis_maintenant")
    assert sprinklers.state == STATE_ON
    assert sprinklers.attributes["pourquoi"] == "Arrosage permis jusqu'à minuit."
    assert state(hass, entry, "calendar", "arrosage_gicleurs_calendrier").state == STATE_ON
    devices = dr.async_get(hass)
    for system in ("boyau", "gicleurs"):
        identifier = (DOMAIN, f"{entry.entry_id}_arrosage_{system}")
        assert devices.async_get_device_by_identifier(identifier, entry.entry_id) is not None

    # Le lendemain (jour impair) : pas un jour d'arrosage.
    await tick(hass, freezer, timedelta(hours=3))
    today = state(hass, entry, "binary_sensor", "arrosage_boyau_permis_aujourd_hui")
    assert today.state == STATE_OFF
    assert today.attributes["pourquoi"].startswith("Jour impair")


@pytest.mark.freeze_time(SUMMER)
async def test_watering_ban_from_news(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    mock_sources.news.return_value = (
        NewsItem(
            "Arrosage interdit", "Interdiction d'arrosage jusqu'à nouvel ordre.", date(2027, 6, 1), None
        ),
        OK,
    )
    entry = make_entry(**{**ALL_OFF, CONF_WATERING: True, "nouvelles": True})
    await setup(hass, entry)

    now = state(hass, entry, "binary_sensor", "arrosage_boyau_permis_maintenant")
    assert now.state == STATE_OFF
    assert now.attributes["pourquoi"].startswith("Interdiction temporaire")
    assert now.attributes["systeme"] == "boyau"
    sprinklers = state(hass, entry, "binary_sensor", "arrosage_gicleurs_permis_maintenant")
    assert sprinklers.state == STATE_OFF
    assert sprinklers.attributes["pourquoi"].startswith("Interdiction temporaire")
    assert state(hass, entry, "binary_sensor", "arrosage_boyau_permis_aujourd_hui").state == STATE_OFF
    summary = state(hass, entry, "sensor", "resume_du_jour")
    assert "Arrosage interdit" in summary.attributes["texte"]


@pytest.mark.freeze_time(SUMMER)
async def test_old_news_is_not_a_ban(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    mock_sources.news.return_value = (
        NewsItem("Arrosage interdit", "Interdiction d'arrosage.", date(2027, 5, 1), None),
        OK,
    )
    entry = make_entry(**{**ALL_OFF, CONF_WATERING: True, "nouvelles": True})
    await setup(hass, entry)
    assert state(hass, entry, "binary_sensor", "arrosage_boyau_permis_maintenant").state == STATE_ON
    summary = state(hass, entry, "sensor", "resume_du_jour")
    assert (
        "Arrosage des pelouses permis aujourd'hui : au boyau de 6 h à 8 h et de 19 h à 22 h, "
        "par gicleurs de 6 h à 8 h et de 22 h à minuit." in summary.attributes["lignes"]
    )


@pytest.mark.freeze_time(TONIGHT)
async def test_ecoparc(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry(**{**ALL_OFF, CONF_ECOPARC: True})
    await setup(hass, entry)

    open_now = state(hass, entry, "binary_sensor", "ecoparc_ouvert")
    assert open_now.state == STATE_OFF
    assert open_now.attributes["aujourd_hui"] == "8 h 30 à 17 h"
    assert state(hass, entry, "sensor", "ecoparc_prochaine_ouverture").state == "2026-12-10T13:30:00+00:00"
    calendar = entity_id(hass, entry, "calendar", "calendrier_ecoparc")
    found = await events(hass, calendar, "2026-12-07T00:00:00-05:00", "2026-12-14T00:00:00-05:00")
    assert len(found) == 4

    # Lundi : fermé toute la journée.
    await tick(hass, freezer, timedelta(hours=4))
    assert state(hass, entry, "binary_sensor", "ecoparc_ouvert").attributes["aujourd_hui"] == "fermé"
    # Jeudi 8 h 30 : ouvert.
    await tick(hass, freezer, timedelta(days=3, hours=8, minutes=40))
    assert state(hass, entry, "binary_sensor", "ecoparc_ouvert").state == STATE_ON
    summary = state(hass, entry, "sensor", "resume_du_jour")
    assert "Écoparc ouvert aujourd'hui de 8 h 30 à 17 h." in summary.attributes["lignes"]


@pytest.mark.freeze_time(TONIGHT)
async def test_water_meter(hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace) -> None:
    entry = make_entry(**{**ALL_OFF, CONF_WATER_METER: True})
    await setup(hass, entry)

    sensor = state(hass, entry, "sensor", "compteur_eau_prochaine_etape")
    assert sensor.state == "221"
    assert sensor.attributes["formulaire"].endswith("/compteurs/entree_lecture")
    calendar = entity_id(hass, entry, "calendar", "calendrier_compteur_eau")
    found = await events(hass, calendar, "2027-07-01T00:00:00-04:00", "2027-09-01T00:00:00-04:00")
    assert [event["start"] for event in found] == ["2027-07-15", "2027-08-14"]
    assert keys(hass, entry) == {
        "calendrier_compteur_eau",
        "compteur_eau_prochaine_etape",
        "groupes_actives",
        "resume_du_jour",
    }


@pytest.mark.freeze_time("2027-07-10 07:00:00-04:00")
async def test_water_meter_in_summary(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    entry = make_entry(**{**ALL_OFF, CONF_WATER_METER: True})
    await setup(hass, entry)
    summary = state(hass, entry, "sensor", "resume_du_jour")
    assert summary.state == "1 sujet aujourd'hui"
    assert summary.attributes["lignes"] == ["Compteur d'eau : demande de lecture annuelle : jeudi."]


@pytest.mark.freeze_time(TONIGHT)
async def test_summary(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry(**EVERYTHING)
    await setup(hass, entry)

    summary = state(hass, entry, "sensor", "resume_du_jour")
    lines = summary.attributes["lignes"]
    assert lines[0] == "Stationnement de nuit permis dans les rues cette nuit."
    # Le lendemain matin, l'avis du soir n'est pas encore publié.
    freezer.move_to("2026-12-07 07:00:00-05:00")
    morning = daily_summary(entry.runtime_data)
    assert morning[0] == (
        "Stationnement de nuit interdit dans les rues cette nuit, sauf avis contraire de la Ville."
    )
    freezer.move_to(TONIGHT)
    assert summary.attributes["texte"].startswith("Bonjour! Voici les nouvelles municipales")
    assert summary.state == f"{len(lines)} sujets aujourd'hui"
    assert any(line.startswith("Alerte près de chez vous") for line in lines)
    assert "Écoparc ouvert aujourd'hui de 8 h 30 à 17 h." in lines

    # À minuit, le résumé est refait pour lundi.
    await tick(hass, freezer, timedelta(hours=3, minutes=11))
    lines = state(hass, entry, "sensor", "resume_du_jour").attributes["lignes"]
    assert "Écoparc fermé aujourd'hui." in lines


@pytest.mark.freeze_time(TONIGHT)
async def test_summary_nothing(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    entry = make_entry(**ALL_OFF)
    await setup(hass, entry)
    summary = state(hass, entry, "sensor", "resume_du_jour")
    assert summary.state == "Rien de spécial aujourd'hui"
    assert summary.attributes["texte"].endswith("Rien de spécial aujourd'hui.")


@pytest.mark.freeze_time("2026-12-07 03:40:00-05:00")
async def test_summary_next_collections_same_day(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    """Deux collectes le même jour, plus tard dans la semaine : une seule phrase."""
    mock_sources.calendar.return_value = (
        CalendarData(
            (
                CityEvent(date(2026, 12, 10), "Collecte des matières recyclables", None, "recyclage"),
                CityEvent(date(2026, 12, 10), "Collecte des matières organiques", None, "organiques"),
            ),
            date(2026, 11, 1),
            date(2026, 12, 1),
        ),
        OK,
    )
    entry = make_entry(**{**ALL_OFF, "collectes": True, CONF_SECTOR: "est"})
    await setup(hass, entry)
    lines = state(hass, entry, "sensor", "resume_du_jour").attributes["lignes"]
    assert lines == ["Prochaine collecte : recyclage et matières organiques jeudi."]
