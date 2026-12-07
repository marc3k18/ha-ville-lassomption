"""Tests du client du site web."""

import aiohttp
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.ville_lassomption.api import VilleLAssomptionClient, VilleLAssomptionError
from custom_components.ville_lassomption.const import POPUP_URL

from .conftest import ALLOWED_BODY


async def test_get_notice(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.post(POPUP_URL, text=ALLOWED_BODY)
    notice = await VilleLAssomptionClient(async_get_clientsession(hass)).async_get_notice()
    assert notice is not None
    assert notice.title == "Stationnement hivernal - PERMIS"
    assert aioclient_mock.mock_calls[0][2] == {"action": "modal_popup", "lang": "fr"}


async def test_no_notice(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.post(POPUP_URL, text="")
    assert await VilleLAssomptionClient(async_get_clientsession(hass)).async_get_notice() is None


@pytest.mark.parametrize(
    "kwargs",
    [{"exc": aiohttp.ClientError()}, {"exc": TimeoutError()}, {"status": 500}, {"text": "<html>"}],
)
async def test_errors(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, kwargs: dict) -> None:
    aioclient_mock.post(POPUP_URL, **kwargs)
    with pytest.raises(VilleLAssomptionError):
        await VilleLAssomptionClient(async_get_clientsession(hass)).async_get_notice()
