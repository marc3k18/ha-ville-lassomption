"""Tests du client du site web."""

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.ville_lassomption.api import VilleLAssomptionClient, VilleLAssomptionError
from custom_components.ville_lassomption.const import (
    POPUP_URL,
    RESULT_BAD_ANSWER,
    RESULT_HTTP_ERROR,
    RESULT_NO_NOTICE,
    RESULT_OK,
    RESULT_UNREACHABLE,
)

from .conftest import ALLOWED_BODY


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
