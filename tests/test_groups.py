"""Groupes activés dans les options, taxes municipales et licence pour chien."""

from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ville_lassomption.api import Reading, VilleLAssomptionError
from custom_components.ville_lassomption.const import (
    CONF_ALERTS,
    CONF_BEACH,
    CONF_CITY_CALENDARS,
    CONF_COLLECTIONS,
    CONF_DOG_LICENCE,
    CONF_NEWS,
    CONF_PARKING,
    CONF_PROPERTY,
    CONF_PUBLIC_NOTICES,
    CONF_RINKS,
    CONF_SCHOOL_TAX,
    CONF_SEASONAL,
    CONF_SECTOR,
    DOMAIN,
    GROUP_DEFAULTS,
    ISSUE_BAD_ANSWER,
    ISSUE_NO_SECTOR,
    NAME,
    RESULT_UNREACHABLE,
)
from custom_components.ville_lassomption.diagnostics import async_get_config_entry_diagnostics

from .conftest import CALENDAR, EMPTY_BEACH, OK_NOTHING, PROPERTY, SCHOOL_TAX_PAGE, TAXES_PAGE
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

    # Le calendrier de la Ville a un 4e versement que la page n'a pas.
    found = await events(hass, calendar_id, "2027-06-01T00:00:00-04:00", "2027-08-01T00:00:00-04:00")
    assert [(event["start"], event["summary"]) for event in found] == [
        ("2027-06-30", "Taxes municipales : 4e versement")
    ]

    # Page sans date : les rappels du calendrier suffisent.
    mock_sources.taxes.side_effect = None
    mock_sources.taxes.return_value = ([], mock_sources.taxes.return_value[1])
    await tick(hass, freezer, timedelta(hours=13))
    payment = state(hass, entry, "sensor", "prochain_versement_taxes")
    assert payment.attributes["date"] == "2027-02-24"
    assert payment.attributes["titre"] == "Taxes municipales : 1er versement"

    # Ni la page ni le calendrier : rien à annoncer.
    mock_sources.calendar.return_value = (
        replace(CALENDAR, events=tuple(e for e in CALENDAR.events if "taxes" not in e.title)),
        mock_sources.calendar.return_value[1],
    )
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

    assert keys(hass, entry) == {"calendrier_licence_chien", "groupes_actives", "resume_du_jour"}
    groups = state(hass, entry, "sensor", "groupes_actives")
    assert groups.state == "1"
    assert groups.attributes["licence_chien"] is True
    assert groups.attributes["stationnement"] is False
    # L'appareil technique et celui de la licence seulement.
    devices = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert sorted(device.name for device in devices) == ["Dog licence", NAME]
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
        "calendrier_sport_loisirs",
        "calendrier_culturel",
        "calendrier_cour_municipale",
        "calendrier_autres",
        "derniere_lecture_calendrier",
        "resultat_lecture_calendrier",
        "derniere_lecture_categories",
        "resultat_lecture_categories",
        "derniere_seance_video",
        "dernier_ordre_du_jour",
        "derniere_lecture_seances_conseil",
        "resultat_lecture_seances_conseil",
        "lire_maintenant",
        "groupes_actives",
        "resume_du_jour",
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
    assert not {
        key
        for key in after
        if "alerte" in key or "nouvelle" in key or ("collecte" in key and "sapins" not in key)
    }
    assert "calendrier_dechets" not in after
    # Les patinoires, ajoutées à mesure, restent.
    assert {"patinoire_1_1", "patinoire_2_4", "calendrier_conseil", "stationnement_nuit"} <= after
    # Le secteur n'est plus cherché ni demandé.
    assert ir.async_get(hass).async_get_issue(DOMAIN, ISSUE_NO_SECTOR) is None
    # Les appareils des groupes désactivés sont retirés, celui des patinoires reste.
    names = {device.name for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)}
    assert "Info-Travaux alerts" not in names
    assert "Recycling collection" not in names
    assert {"Outdoor rinks", "Night street parking", NAME} <= names


@pytest.mark.freeze_time(TONIGHT)
async def test_devices(hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace) -> None:
    """Un appareil par groupe, relié à l'appareil technique."""
    entry = make_entry(**{CONF_SECTOR: "est"})
    await setup(hass, entry)
    registry = er.async_get(hass)
    devices = dr.async_get(hass)

    def device_of(domain: str, key: str) -> dr.DeviceEntry:
        entity = registry.async_get(entity_id(hass, entry, domain, key))
        assert entity is not None
        device = devices.async_get(entity.device_id)
        assert device is not None
        return device

    main = device_of("button", "lire_maintenant")
    assert main.name == NAME
    assert device_of("sensor", "resultat_lecture_taxes") == main
    recycling = device_of("binary_sensor", "collecte_recyclage_demain")
    assert recycling.name == "Recycling collection"
    assert recycling.via_device_id == main.id
    assert device_of("calendar", "calendrier_recyclage") == recycling
    assert device_of("sensor", "prochaine_collecte_recyclage") == recycling
    assert device_of("sensor", "stationnement_nuit").name == "Night street parking"
    assert device_of("event", "nouvelle_alerte").name == "Info-Travaux alerts"
    # Le calendrier porte le nom de son appareil.
    assert state(hass, entry, "calendar", "calendrier_recyclage").name == "Recycling collection"
    assert (
        state(hass, entry, "binary_sensor", "collecte_recyclage_demain").name
        == "Recycling collection Tomorrow"
    )


BEACH_TEXT = (
    "<strong>Horaire :</strong> Lundi au dimanche  10 h à 17 h\n"
    "<strong>SURVEILLANCE DE LA PLAGE TERMINÉE</strong>\n"
    "<strong>État de la plage :</strong> <strong>Accessible</strong>\n"
    "<strong>Qualité de l&apos;eau :</strong> <strong>B: Bonne</strong>\n"
    "<strong>Mise à jour :</strong> 1er septembre - 14 h 59"
)


@pytest.mark.freeze_time(TONIGHT)
async def test_beach(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace, freezer: FrozenDateTimeFactory
) -> None:
    entry = make_entry(**{**ALL_OFF, CONF_BEACH: True})
    await setup(hass, entry)

    status = state(hass, entry, "sensor", "plage_etat")
    assert status.state == "Accessible"
    assert status.attributes["surveillance"] == "SURVEILLANCE DE LA PLAGE TERMINÉE"
    assert status.attributes["mise_a_jour"] == "1er septembre - 14 h 59"
    quality = state(hass, entry, "sensor", "plage_qualite_eau")
    assert quality.state == "b"
    assert quality.attributes["texte"] == "B: Bonne"
    assert state(hass, entry, "binary_sensor", "plage_surveillee").state == "off"
    assert state(hass, entry, "sensor", "resultat_lecture_plage").state == "ok"

    # Hors saison, la Ville peut retirer le texte : rien de publié, sans erreur.
    mock_sources.beach.return_value = (EMPTY_BEACH, OK_NOTHING)
    await tick(hass, freezer, timedelta(hours=1, minutes=1))
    assert state(hass, entry, "sensor", "plage_etat").state == "unknown"
    assert state(hass, entry, "sensor", "plage_qualite_eau").state == "unknown"
    assert state(hass, entry, "binary_sensor", "plage_surveillee").state == "off"
    assert state(hass, entry, "sensor", "resultat_lecture_plage").state == "aucun_avis"


@pytest.mark.freeze_time(TONIGHT)
async def test_seasonal_events(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    """Ventes-débarras et collecte des sapins repérées dans le calendrier, sans les retirer des activités."""
    entry = make_entry(**{CONF_SECTOR: "est"})
    await setup(hass, entry)

    sale = state(hass, entry, "calendar", "calendrier_vente_debarras")
    assert sale.attributes["message"] == "Vente-débarras gratuite"
    assert sale.attributes["start_time"].startswith("2027-05-22")
    found = await events(hass, sale.entity_id, "2027-05-01T00:00:00-04:00", "2027-06-01T00:00:00-04:00")
    assert [event["start"] for event in found] == ["2027-05-22", "2027-05-23"]

    trees = state(hass, entry, "sensor", "prochain_collecte_sapins")
    assert float(trees.state) == 34
    assert trees.attributes["date"] == "2027-01-09"
    assert state(hass, entry, "binary_sensor", "collecte_sapins_aujourd_hui").state == "off"
    assert state(hass, entry, "sensor", "prochain_distribution_compost").state == "unknown"

    # Les mêmes dates restent dans les activités de la Ville.
    activities = entity_id(hass, entry, "calendar", "calendrier_activites")
    found = await events(hass, activities, "2027-05-01T00:00:00-04:00", "2027-06-01T00:00:00-04:00")
    assert len(found) == 2


@pytest.mark.freeze_time("2027-05-22T14:00:00+00:00")
async def test_garage_sale_today(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    entry = make_entry(**{CONF_SECTOR: "est"})
    await setup(hass, entry)
    assert state(hass, entry, "binary_sensor", "vente_debarras_aujourd_hui").state == "on"
    summary = state(hass, entry, "sensor", "resume_du_jour")
    assert "Ventes-débarras permises aujourd'hui." in summary.attributes["texte"]


@pytest.mark.freeze_time(TONIGHT)
async def test_school_tax(hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace) -> None:
    """Option désactivée par défaut : rien n'est lu; activée, un calendrier et un capteur."""
    entry = make_entry(**{CONF_SECTOR: "est", CONF_SCHOOL_TAX: True})
    await setup(hass, entry)
    payment = state(hass, entry, "sensor", "prochain_versement_taxe_scolaire")
    assert float(payment.state) == 3
    assert payment.attributes["titre"] == "Taxe scolaire : 2e versement"
    assert payment.attributes["page"] == SCHOOL_TAX_PAGE
    calendar_id = entity_id(hass, entry, "calendar", "calendrier_taxe_scolaire")
    found = await events(hass, calendar_id, "2026-08-01T00:00:00-04:00", "2026-12-31T00:00:00-05:00")
    assert [event["start"] for event in found] == ["2026-08-10", "2026-09-10", "2026-12-09"]
    assert state(hass, entry, "sensor", "resultat_lecture_taxe_scolaire").state == "ok"
    summary = state(hass, entry, "sensor", "resume_du_jour")
    assert "Taxe scolaire : 2e versement mercredi." in summary.attributes["texte"]


@pytest.mark.freeze_time(TONIGHT)
async def test_public_notices(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    entry = make_entry(**{CONF_SECTOR: "est"})
    await setup(hass, entry)
    notice = state(hass, entry, "sensor", "dernier_avis_public")
    assert notice.state == "Assemblée publique de consultation : Règlement 300-82-2026"
    assert notice.attributes["date"] == "2026-12-02"
    assert notice.attributes["lien"].endswith("a.pdf")
    assert len(notice.attributes["avis"]) == 2
    assert state(hass, entry, "sensor", "resultat_lecture_avis_publics").state == "ok"
    # La taxe scolaire est désactivée par défaut : sa page n'est pas lue.
    assert mock_sources.school_tax.call_count == 0
    assert "prochain_versement_taxe_scolaire" not in keys(hass, entry)

    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_PUBLIC_NOTICES: False, CONF_SEASONAL: False}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    after = keys(hass, entry)
    assert "dernier_avis_public" not in after
    assert not {key for key in after if "debarras" in key or "sapins" in key or "compost" in key}


@pytest.mark.freeze_time(TONIGHT)
async def test_winter_lots_and_council(
    hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    """Stationnement permis l'hiver avec le stationnement de nuit, séances avec les calendriers."""
    entry = make_entry(**{CONF_SECTOR: "est"})
    await setup(hass, entry)
    lot = state(hass, entry, "sensor", "stationnement_permis_proche")
    assert lot.state == "Parc des Moissons"
    assert lot.attributes["places"] == 20
    assert lot.attributes["distance_m"] == 850
    assert len(lot.attributes["stationnements"]) == 2
    assert state(hass, entry, "sensor", "resultat_lecture_stationnements_hiver").state == "ok"

    video = state(hass, entry, "sensor", "derniere_seance_video")
    assert video.state == "Séance ordinaire du conseil municipal - 8 décembre 2026"
    assert video.attributes["date"] == "2026-12-09"
    assert video.attributes["lien"] == "https://www.youtube.com/watch?v=abc"
    agenda = state(hass, entry, "sensor", "dernier_ordre_du_jour")
    assert agenda.state == "Séance ordinaire du 8 décembre 2026"
    assert agenda.attributes["lien"].endswith("oj20261208.pdf")
    assert [item["titre"] for item in agenda.attributes["meme_jour"]] == ["Séance extraordinaire du budget"]
    assert state(hass, entry, "sensor", "resultat_lecture_seances_conseil").state == "ok"

    # Ma propriété est désactivée par défaut : rien n'est lu.
    assert mock_sources.my_property.call_count == 0
    assert not {"priorite_deneigement", "district", "valeur_role", "zone_inondable"} & keys(hass, entry)

    hass.config_entries.async_update_entry(
        entry, options={**entry.options, CONF_PARKING: False, CONF_CITY_CALENDARS: False}
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    after = keys(hass, entry)
    assert not {"stationnement_permis_proche", "derniere_seance_video", "dernier_ordre_du_jour"} & after


@pytest.mark.freeze_time(TONIGHT)
async def test_my_property(hass: HomeAssistant, mock_read: AsyncMock, mock_sources: SimpleNamespace) -> None:
    entry = make_entry(**{CONF_SECTOR: "est", CONF_PROPERTY: True})
    await setup(hass, entry)
    snow = state(hass, entry, "sensor", "priorite_deneigement")
    assert snow.state == "1"
    assert snow.attributes["rue"] == "RANG DE LA PRESQU'ILE"
    district = state(hass, entry, "sensor", "district")
    assert district.state == "Joseph-Édouard-Faribault"
    assert district.attributes["numero"] == 3
    assert district.attributes["conseiller"] == "Jonathan Gariépy"
    value = state(hass, entry, "sensor", "valeur_role")
    assert float(value.state) == 938900
    assert value.attributes["unit_of_measurement"] == "CAD"
    assert value.attributes["terrain"] == 252000
    assert value.attributes["variation_pourcent"] == 22.5
    assert "proprietaire" not in value.attributes
    flood = state(hass, entry, "binary_sensor", "zone_inondable")
    assert flood.state == "on"
    assert flood.attributes["risque"] == "Faible"
    assert state(hass, entry, "sensor", "resultat_lecture_propriete").state == "ok"
    entity = er.async_get(hass).async_get(entity_id(hass, entry, "sensor", "district"))
    assert entity is not None
    device = dr.async_get(hass).async_get(entity.device_id)
    assert device is not None
    assert (DOMAIN, f"{entry.entry_id}_ma_propriete") in device.identifiers

    # Adresse introuvable au rôle : la zone inondable est inconnue, le reste reste là.
    mock_sources.my_property.return_value = (replace(PROPERTY, assessment=None, flood=None), OK_NOTHING)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert state(hass, entry, "binary_sensor", "zone_inondable").state == STATE_UNAVAILABLE
    assert state(hass, entry, "sensor", "valeur_role").state == "unknown"
    assert state(hass, entry, "sensor", "district").state == "Joseph-Édouard-Faribault"
