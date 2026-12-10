"""Tests du client du site web."""

from datetime import date
from zoneinfo import ZoneInfo

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.ville_lassomption.api import VilleLAssomptionClient, VilleLAssomptionError
from custom_components.ville_lassomption.const import (
    ALERT_ZONES_URL,
    ALERTS_URL,
    CALENDAR_URL,
    ECOPARC_URL,
    LIBRARY_CALENDAR_URL,
    NEWS_URL,
    POPUP_URL,
    PUBLIC_NOTICES_URL,
    RESULT_BAD_ANSWER,
    RESULT_HTTP_ERROR,
    RESULT_NO_NOTICE,
    RESULT_OK,
    RESULT_UNREACHABLE,
    RINK_LAYERS,
    RINKS_URL,
    SCHOOL_TAX_URL,
    SECTOR_EAST,
    SECTOR_LAYERS,
    SECTOR_WEST,
    SECTORS_URL,
    TAXES_URL,
)

from .conftest import ALLOWED_BODY, ECOPARC_PAGE, FIXTURES


def client(hass: HomeAssistant) -> VilleLAssomptionClient:
    return VilleLAssomptionClient(async_get_clientsession(hass))


async def test_read(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.post(POPUP_URL, text=ALLOWED_BODY)
    reading = await client(hass).async_read()
    assert reading.result == RESULT_OK
    assert reading.http_status == 200
    assert reading.duration_ms is not None
    assert reading.error is None
    assert reading.raw == ALLOWED_BODY
    assert reading.notice is not None
    assert reading.notice.title == "Stationnement hivernal - PERMIS"
    assert aioclient_mock.mock_calls[0][2] == {"action": "modal_popup", "lang": "fr"}


async def test_no_notice(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.post(POPUP_URL, text="")
    reading = await client(hass).async_read()
    assert reading.result == RESULT_NO_NOTICE
    assert reading.notice is None
    assert await client(hass).async_get_notice() is None


@pytest.mark.parametrize(
    ("kwargs", "result", "status"),
    [
        ({"exc": aiohttp.ClientError("refusé")}, RESULT_UNREACHABLE, None),
        ({"exc": aiohttp.ClientError()}, RESULT_UNREACHABLE, None),
        ({"exc": TimeoutError()}, RESULT_UNREACHABLE, None),
        ({"status": 500}, RESULT_HTTP_ERROR, 500),
        ({"text": "<html>"}, RESULT_BAD_ANSWER, 200),
    ],
)
async def test_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kwargs: dict, result: str, status: int | None
) -> None:
    aioclient_mock.post(POPUP_URL, **kwargs)
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read()
    assert err.value.reading.result == result
    assert err.value.reading.http_status == status
    assert err.value.reading.error


def page(*titles: str) -> str:
    """Une page du calendrier avec une case par titre, le 10 du mois."""
    boxes = "".join(
        f'<div class="calendarbox"><h2><span>10</span>&nbsp;Mois</h2>'
        f'<h5><a href="https://www.ville.lassomption.qc.ca/x/?">{title}</a></h5></div>'
        for title in titles
    )
    return f'<div class="wrap-calendar">{boxes}</div>'


async def test_read_calendar(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(CALENDAR_URL.format(month=11, year=2026), text=page())
    aioclient_mock.get(
        CALENDAR_URL.format(month=12, year=2026), text=page("Collecte des matières recyclables")
    )
    aioclient_mock.get(CALENDAR_URL.format(month=1, year=2027), text=page("Séance du conseil", "Patin libre"))
    aioclient_mock.get(CALENDAR_URL.format(month=2, year=2027), text=page())
    data, reading = await client(hass).async_read_calendar(date(2026, 12, 7))
    assert reading.result == RESULT_OK
    assert reading.http_status == 200
    assert [(event.day, event.kind) for event in data.events] == [
        (date(2026, 12, 10), "recyclage"),
        (date(2027, 1, 10), "conseil"),
        (date(2027, 1, 10), "activites"),
    ]
    assert data.first_month == date(2026, 11, 1)
    assert data.last_month == date(2027, 1, 1)
    assert aioclient_mock.call_count == 4


async def test_read_calendar_errors(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(CALENDAR_URL.format(month=11, year=2026), text="<html>maintenance</html>")
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_calendar(date(2026, 12, 7))
    assert err.value.reading.result == RESULT_BAD_ANSWER
    assert err.value.reading.raw == "<html>maintenance</html>"

    aioclient_mock.clear_requests()
    aioclient_mock.get(CALENDAR_URL.format(month=11, year=2026), status=404)
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_calendar(date(2026, 12, 7))
    assert err.value.reading.result == RESULT_HTTP_ERROR
    assert err.value.reading.http_status == 404


NEWS_PAGE = (
    '<section class="newsdetails"><h3 class="text-sm">Bonne année</h3>'
    '<span class="date-news">Jeudi, 1er janvier 2027</span><div>Texte.</div></section>'
)


async def test_read_news(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(NEWS_URL, text=NEWS_PAGE)
    item, reading = await client(hass).async_read_news()
    assert item.title == "Bonne année"
    assert item.published == date(2027, 1, 1)
    assert item.text == "Texte."
    assert reading.result == RESULT_OK

    aioclient_mock.clear_requests()
    aioclient_mock.get(NEWS_URL, text="<html></html>")
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_news()
    assert err.value.reading.result == RESULT_BAD_ANSWER


async def test_read_taxes(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(TAXES_URL, text="<li>1<sup>er</sup> versement : le mercredi 24 février 2027</li>")
    events, reading = await client(hass).async_read_taxes()
    assert [event.day for event in events] == [date(2027, 2, 24)]
    assert events[0].url == TAXES_URL
    assert reading.result == RESULT_OK

    aioclient_mock.clear_requests()
    aioclient_mock.get(TAXES_URL, text="<html></html>")
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_taxes()
    assert err.value.reading.result == RESULT_BAD_ANSWER


async def test_read_school_taxes(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(SCHOOL_TAX_URL, text=(FIXTURES / "taxe_scolaire.html").read_text(encoding="utf-8"))
    events, reading = await client(hass).async_read_school_taxes()
    assert [event.day for event in events] == [date(2026, 8, 10), date(2026, 9, 10), date(2026, 12, 9)]
    assert events[0].url == SCHOOL_TAX_URL
    assert reading.result == RESULT_OK

    aioclient_mock.clear_requests()
    aioclient_mock.get(SCHOOL_TAX_URL, text="<html></html>")
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_school_taxes()
    assert err.value.reading.result == RESULT_BAD_ANSWER


async def test_read_public_notices(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(PUBLIC_NOTICES_URL, text=(FIXTURES / "avis_publics.html").read_text(encoding="utf-8"))
    notices, reading = await client(hass).async_read_public_notices()
    assert len(notices) == 3
    assert reading.result == RESULT_OK

    aioclient_mock.clear_requests()
    aioclient_mock.get(PUBLIC_NOTICES_URL, text="<html></html>")
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_public_notices()
    assert err.value.reading.result == RESULT_BAD_ANSWER


async def test_read_alerts(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    points = {
        "features": [
            {
                "attributes": {
                    "globalid": "{AAA}",
                    "type_de_travaux": "Travaux en urgence",
                    "liste_des_travaux_durgence": "Bris d'aqueduc",
                    "adresse": "790, montée Saint-Sulpice",
                },
                "geometry": {"x": -73.42, "y": 45.83},
            }
        ]
    }
    aioclient_mock.get(ALERTS_URL, json=points)
    aioclient_mock.get(ALERT_ZONES_URL, json={"features": []})
    alerts, reading = await client(hass).async_read_alerts((45.83, -73.42), ZoneInfo("America/Toronto"))
    assert reading.result == RESULT_OK
    assert [alert.title for alert in alerts] == ["Bris d'aqueduc : 790, montée Saint-Sulpice"]
    assert alerts[0].distance_m == 0
    params = aioclient_mock.mock_calls[0][1].query
    assert params["f"] == "json"
    assert "personne_ressource" not in params["outFields"]
    assert "type_de_travaux" in params["outFields"]

    aioclient_mock.clear_requests()
    aioclient_mock.get(ALERTS_URL, json={"error": {"code": 500, "message": "panne"}})
    aioclient_mock.get(ALERT_ZONES_URL, json={"features": []})
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_alerts(None, ZoneInfo("America/Toronto"))
    assert err.value.reading.result == RESULT_BAD_ANSWER
    assert "panne" in err.value.reading.error

    aioclient_mock.clear_requests()
    aioclient_mock.get(ALERTS_URL, text="pas du json")
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_alerts(None, ZoneInfo("America/Toronto"))
    assert err.value.reading.result == RESULT_BAD_ANSWER
    assert err.value.reading.raw == "pas du json"


async def test_read_rinks(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    for layer in RINK_LAYERS:
        features = [{"attributes": {"OBJECTID": layer, "Parc": f"Parc {layer}", "Condition": "Ouverte"}}]
        aioclient_mock.get(RINKS_URL.format(layer=layer), json={"features": features})
    rinks, reading = await client(hass).async_read_rinks()
    assert reading.result == RESULT_OK
    assert [rink.name for rink in rinks] == ["Parc 1", "Parc 2", "Parc 3"]

    aioclient_mock.clear_requests()
    for layer in RINK_LAYERS:
        aioclient_mock.get(RINKS_URL.format(layer=layer), json={"oups": True})
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_rinks()
    assert err.value.reading.result == RESULT_BAD_ANSWER


@pytest.mark.parametrize(
    ("east", "west", "sector"),
    [
        ([{"attributes": {"OBJECTID": 1}}], [], SECTOR_EAST),
        ([], [{"attributes": {"OBJECTID": 1}}], SECTOR_WEST),
        ([], [], None),
    ],
)
async def test_find_sector(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, east: list, west: list, sector: str | None
) -> None:
    aioclient_mock.get(SECTORS_URL.format(layer=SECTOR_LAYERS[SECTOR_EAST]), json={"features": east})
    aioclient_mock.get(SECTORS_URL.format(layer=SECTOR_LAYERS[SECTOR_WEST]), json={"features": west})
    assert await client(hass).async_find_sector(45.83, -73.42) == sector
    params = aioclient_mock.mock_calls[0][1].query
    assert params["geometry"] == "-73.42,45.83"


async def test_find_sector_error(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(SECTORS_URL.format(layer=SECTOR_LAYERS[SECTOR_EAST]), json={"error": "panne"})
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_find_sector(45.83, -73.42)
    assert err.value.reading.result == RESULT_BAD_ANSWER


async def test_read_categories(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    for month, year in ((12, 2026), (1, 2027), (2, 2027)):
        aioclient_mock.get(
            CALENDAR_URL.format(month=month, year=year),
            params={"categorie[]": "14"},
            text=page("Spectacle de Noël") if month == 12 else page(),
        )
        aioclient_mock.get(
            LIBRARY_CALENDAR_URL.format(month=month, year=year),
            params={"categorie[]": "18"},
            text=page("Exposition") if month == 1 else page(),
        )
    found, reading = await client(hass).async_read_categories(
        date(2026, 12, 7), ("culturel", "biblio_expositions")
    )
    assert reading.result == RESULT_OK
    assert [(e.title, e.kind) for e in found["culturel"]] == [("Spectacle de Noël", "culturel")]
    assert [(e.day, e.kind) for e in found["biblio_expositions"]] == [
        (date(2027, 1, 10), "biblio_expositions")
    ]
    assert aioclient_mock.call_count == 6

    aioclient_mock.clear_requests()
    aioclient_mock.get(
        CALENDAR_URL.format(month=12, year=2026), params={"categorie[]": "6"}, text="<html></html>"
    )
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_categories(date(2026, 12, 7), ("sport_loisirs",))
    assert err.value.reading.result == RESULT_BAD_ANSWER


async def test_read_ecoparc(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(ECOPARC_URL, text=ECOPARC_PAGE)
    hours, reading = await client(hass).async_read_ecoparc()
    assert reading.result == RESULT_OK
    assert len(hours.seasons) == 2

    aioclient_mock.clear_requests()
    aioclient_mock.get(ECOPARC_URL, text="<html>Bienvenue</html>")
    with pytest.raises(VilleLAssomptionError) as err:
        await client(hass).async_read_ecoparc()
    assert err.value.reading.result == RESULT_BAD_ANSWER
