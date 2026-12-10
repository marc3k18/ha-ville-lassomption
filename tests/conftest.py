"""Fixtures communes."""

from collections.abc import Generator
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ville_lassomption.api import CalendarData, Reading
from custom_components.ville_lassomption.city import (
    TYPE_BOIL_ON,
    TYPE_PLANNED,
    TYPE_URGENT,
    Agenda,
    Alert,
    Assessment,
    Beach,
    CityEvent,
    Council,
    CouncilVideo,
    District,
    FloodZone,
    NewsItem,
    Property,
    PublicNotice,
    Rink,
    SnowPriority,
    WinterLot,
    parse_ecoparc,
)
from custom_components.ville_lassomption.const import DOMAIN, NAME, RESULT_NO_NOTICE, RESULT_OK
from custom_components.ville_lassomption.parser import parse_response

# « À » écrit comme le site l'envoie (échappement JSON).
A_GRAVE = "\\" + "u00c0"
# Vraie réponse du site de la Ville le 6 décembre 2026.
ALLOWED_BODY = chr(0xFEFF) + (
    '{"id":"36","lang":"fr","titre":"Stationnement hivernal - PERMIS",'
    '"texte":"<span style=\\"font-weight: bold;\\">STATIONNEMENT DE NUIT <br>DU 6 AU 7<\\/span>'
    '<span style=\\"font-weight: bold;\\">&nbsp;D&Eacute;CEMBRE<\\/span><div><div>'
    '<span style=\\"font-weight: bold;\\">PERMIS DE MINUIT ' + A_GRAVE + ' 6 H<\\/span> <\\/div> <\\/div>",'
    '"image":"stationnement-hivernal-permis.png","color":"#618d3d","lien":""}'
)
ALLOWED_NOTICE = parse_response(ALLOWED_BODY)
ALLOWED_READING = Reading(RESULT_OK, ALLOWED_NOTICE, 200, 120, None, ALLOWED_BODY)
OK = Reading(RESULT_OK, None, 200, 50)
OK_NOTHING = Reading(RESULT_NO_NOTICE, None, 200, 50)

CLIENT = "custom_components.ville_lassomption.VilleLAssomptionClient.async_read"
FLOW_CLIENT = "custom_components.ville_lassomption.config_flow.VilleLAssomptionClient.async_get_notice"
FLOW_SECTOR = "custom_components.ville_lassomption.config_flow.VilleLAssomptionClient.async_find_sector"
API = "custom_components.ville_lassomption.api.VilleLAssomptionClient"

PAGE = "https://www.ville.lassomption.qc.ca/collectes/"
CALENDAR = CalendarData(
    events=(
        CityEvent(date(2026, 12, 6), "Collecte des matières recyclables", PAGE, "recyclage"),
        CityEvent(date(2026, 12, 7), "Collecte des déchets (secteur EST)", PAGE, "dechets", "est"),
        CityEvent(date(2026, 12, 8), "Collecte des déchets (secteur OUEST)", PAGE, "dechets", "ouest"),
        CityEvent(date(2026, 12, 8), "Séance ordinaire du conseil", None, "conseil"),
        CityEvent(date(2026, 12, 12), "Marché de Noël", None, "activites"),
        CityEvent(
            date(2027, 1, 9), "Collecte de sapins naturels par le Club du Cégep - 15 $", None, "activites"
        ),
        CityEvent(date(2027, 1, 14), "Collecte des matières recyclables", PAGE, "recyclage"),
        CityEvent(
            date(2027, 2, 24), "Rappel - 1er versement du compte de taxes municipales", None, "activites"
        ),
        CityEvent(date(2027, 5, 22), "Vente-débarras gratuite", None, "activites"),
        CityEvent(date(2027, 5, 23), "Vente-débarras gratuite", None, "activites"),
        CityEvent(
            date(2027, 6, 30), "Rappel - 4e versement du compte de taxes municipales", None, "activites"
        ),
    ),
    first_month=date(2026, 11, 1),
    last_month=date(2027, 12, 1),
)


def alert(uid: str, kind: str, title: str, created: datetime, **kwargs: object) -> Alert:
    """Une alerte de la carte Info-Travaux."""
    values: dict[str, object] = {
        "nature": None,
        "text": f"{kind}\n{title}",
        "start": created,
        "end": None,
        "lifted": None,
        "distance_m": 5000,
        "in_zone": False,
    }
    values.update(kwargs)
    return Alert(uid=uid, kind=kind, title=title, created=created, **values)  # type: ignore[arg-type]


NEAR = alert(
    "a1",
    TYPE_URGENT,
    "Bris d'aqueduc : 790, montée Saint-Sulpice",
    datetime(2026, 12, 6, 20, tzinfo=UTC),
    distance_m=120,
)
BOIL = alert(
    "a2",
    TYPE_BOIL_ON,
    "Avis d'ébullition préventive : rue A",
    datetime(2026, 12, 5, tzinfo=UTC),
    in_zone=True,
)
FAR = alert(
    "a3",
    TYPE_PLANNED,
    "Réfection de chaussée : rue B",
    datetime(2026, 12, 4, tzinfo=UTC),
    end=datetime(2026, 12, 20, tzinfo=UTC),
)
DONE = alert(
    "a4",
    TYPE_PLANNED,
    "Travaux finis : rue C",
    datetime(2026, 11, 1, tzinfo=UTC),
    end=datetime(2026, 12, 1, tzinfo=UTC),
)
NEW = alert("a5", TYPE_URGENT, "Fuite d'eau : rue D", datetime(2026, 12, 7, 2, tzinfo=UTC))
ALERTS = [NEAR, BOIL, FAR, DONE]

NEWS = NewsItem("Offre d'emploi", "Premier paragraphe.\n\nDeuxième.", date(2026, 12, 2), None)

RINKS = [
    Rink("1_1", "Parc Laurentien", "ouverte", "Bonne", "1, rue A", "1", "10 h à 21 h", None, None),
    Rink("2_4", "Parc du Partage 1", "fermee", None, None, None, None, None, "Fermée pour la saison"),
]
TAXES_PAGE = "https://www.ville.lassomption.qc.ca/paiement-taxes/"
TAXES = [
    CityEvent(date(2027, 1, 22), "Taxes municipales : envoi des comptes", TAXES_PAGE, "envoi_taxes"),
    CityEvent(date(2027, 2, 24), "Taxes municipales : 1er versement", TAXES_PAGE, "versement_taxes"),
    CityEvent(date(2027, 4, 21), "Taxes municipales : 2e versement", TAXES_PAGE, "versement_taxes"),
]

BEACH = Beach(
    status="Accessible",
    quality="b",
    quality_text="B: Bonne",
    supervision="SURVEILLANCE DE LA PLAGE TERMINÉE",
    hours="Lundi au dimanche 10 h à 17 h",
    updated="1er septembre - 14 h 59",
    text="État de la plage : Accessible",
)
SCHOOL_TAX_PAGE = "https://cssda.gouv.qc.ca/citoyens/taxe-scolaire/"
SCHOOL_TAX = [
    CityEvent(date(2026, 8, 10), "Taxe scolaire : envoi du compte", SCHOOL_TAX_PAGE, "envoi_taxe_scolaire"),
    CityEvent(date(2026, 9, 10), "Taxe scolaire : 1er versement", SCHOOL_TAX_PAGE, "versement_taxe_scolaire"),
    CityEvent(date(2026, 12, 9), "Taxe scolaire : 2e versement", SCHOOL_TAX_PAGE, "versement_taxe_scolaire"),
]
NOTICES_FILE = "https://www.ville.lassomption.qc.ca/download.php?filename="
PUBLIC_NOTICES = [
    PublicNotice(
        date(2026, 12, 2),
        "Assemblée publique de consultation : Règlement 300-82-2026",
        f"{NOTICES_FILE}a.pdf",
    ),
    PublicNotice(date(2026, 11, 18), "Dérogations mineures - décembre 2026", f"{NOTICES_FILE}b.pdf"),
]

EMPTY_BEACH = Beach(None, None, None, None, None, None, None)

FIXTURES = Path(__file__).parent / "fixtures"
ECOPARC_PAGE = (FIXTURES / "ecoparc.html").read_text(encoding="utf-8")
ECOPARC = parse_ecoparc(ECOPARC_PAGE)
CATEGORIES = {
    "culturel": (CityEvent(date(2026, 12, 13), "Spectacle - Noël ensemble", None, "culturel"),),
    "sport_loisirs": (),
    "cour_municipale": (
        CityEvent(date(2026, 12, 9), "Séance de la cour municipale", None, "cour_municipale"),
    ),
    "autres": (CityEvent(date(2026, 12, 6), "La guignolée", None, "autres"),),
    "biblio_bibliotheque": (
        CityEvent(date(2026, 12, 12), "Créez à la succursale Gareau", None, "biblio_bibliotheque"),
    ),
}

WINTER_LOTS = [
    WinterLot("Parc des Moissons", "Adjacent au 1130 boulevard Jacques-Degeay", 20, "22h à 6h", 850.4),
    WinterLot("Parc Roger-Toupin", "106 rue Beaurivage", 12, "22h à 6h", 2400.0),
]
PROPERTY = Property(
    assessment=Assessment(
        2501, "PRESQU'ILE", "2501 rang de la PRESQU'ILE", 252000, 686900, 938900, 766500, 22.5
    ),
    district=District(
        3, "Joseph-Édouard-Faribault", "Jonathan Gariépy", "jgariepy@ville.lassomption.qc.ca", "450 589-5671"
    ),
    snow=SnowPriority("RANG DE LA PRESQU'ILE", 1, 12.3),
    flood=FloodZone(True, "Faible", "2501 rang de la Presqu'Ile"),
)
COUNCIL = Council(
    video=CouncilVideo(
        "Séance ordinaire du conseil municipal - 8 décembre 2026",
        date(2026, 12, 9),
        "https://www.youtube.com/watch?v=abc",
    ),
    agendas=(
        Agenda(
            date(2026, 12, 8),
            "Séance ordinaire",
            "https://www.ville.lassomption.qc.ca/download.php?filename=oj20261208.pdf",
        ),
        Agenda(
            date(2026, 12, 8),
            "Séance extraordinaire du budget",
            "https://www.ville.lassomption.qc.ca/download.php?filename=oj20261208extrabudget.pdf",
        ),
        Agenda(
            date(2026, 11, 10),
            "Séance ordinaire",
            "https://www.ville.lassomption.qc.ca/download.php?filename=oj20261110-vf.pdf",
        ),
    ),
)

NEW_RINK = Rink("3_7", "Parc Nouveau", "ouverte_passable", None, None, None, None, None, None)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Active l'intégration maison dans chaque test."""


@pytest.fixture
def mock_entry() -> MockConfigEntry:
    """Une entrée de configuration sans options (comme celles d'avant les collectes)."""
    return MockConfigEntry(domain=DOMAIN, title=NAME, data={}, unique_id=DOMAIN)


@pytest.fixture
def mock_sources() -> Generator[SimpleNamespace]:
    """Remplace la lecture des autres sources (calendrier, alertes, nouvelles, patinoires, taxes, secteur)."""
    with (
        patch(f"{API}.async_read_calendar", AsyncMock(return_value=(CALENDAR, OK))) as calendar,
        patch(f"{API}.async_read_alerts", AsyncMock(return_value=(ALERTS, OK))) as alerts,
        patch(f"{API}.async_read_news", AsyncMock(return_value=(NEWS, OK))) as news,
        patch(f"{API}.async_read_rinks", AsyncMock(return_value=(RINKS, OK))) as rinks,
        patch(f"{API}.async_read_taxes", AsyncMock(return_value=(TAXES, OK))) as taxes,
        patch(f"{API}.async_read_beach", AsyncMock(return_value=(BEACH, OK))) as beach,
        patch(f"{API}.async_read_categories", AsyncMock(return_value=(CATEGORIES, OK))) as categories,
        patch(f"{API}.async_read_ecoparc", AsyncMock(return_value=(ECOPARC, OK))) as ecoparc,
        patch(f"{API}.async_find_sector", AsyncMock(return_value="est")) as sector,
        patch(f"{API}.async_read_school_taxes", AsyncMock(return_value=(SCHOOL_TAX, OK))) as school_tax,
        patch(f"{API}.async_read_public_notices", AsyncMock(return_value=(PUBLIC_NOTICES, OK))) as notices,
        patch(f"{API}.async_read_winter_lots", AsyncMock(return_value=(WINTER_LOTS, OK))) as winter_lots,
        patch(f"{API}.async_read_property", AsyncMock(return_value=(PROPERTY, OK))) as my_property,
        patch(f"{API}.async_read_council", AsyncMock(return_value=(COUNCIL, OK))) as council,
    ):
        yield SimpleNamespace(
            calendar=calendar,
            alerts=alerts,
            news=news,
            rinks=rinks,
            taxes=taxes,
            beach=beach,
            categories=categories,
            ecoparc=ecoparc,
            sector=sector,
            school_tax=school_tax,
            public_notices=notices,
            winter_lots=winter_lots,
            my_property=my_property,
            council=council,
        )


@pytest.fixture
def mock_read(mock_sources: SimpleNamespace) -> Generator[AsyncMock]:
    """Remplace la lecture du site faite par l'intégration."""
    with patch(CLIENT, AsyncMock(return_value=ALLOWED_READING)) as mock:
        yield mock
