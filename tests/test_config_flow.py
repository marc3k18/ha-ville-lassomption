"""Tests de la configuration et des options."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ville_lassomption.api import Reading, VilleLAssomptionError
from custom_components.ville_lassomption.const import (
    CONF_ALERTS,
    CONF_CIVIC_PARITY,
    CONF_COLLECTIONS,
    CONF_DOG_LICENCE,
    CONF_RADIUS,
    CONF_RINKS,
    CONF_SECTOR,
    CONF_TAXES,
    CONF_WATERING_SYSTEM,
    DOMAIN,
    GROUP_DEFAULTS,
    NAME,
    RESULT_UNREACHABLE,
)

from .conftest import FLOW_CLIENT, FLOW_SECTOR

SETUP = "custom_components.ville_lassomption.async_setup_entry"
DOWN = VilleLAssomptionError(Reading(RESULT_UNREACHABLE, error="down"))


def sector_default(result: dict) -> str | None:
    """Valeur proposée pour le secteur dans le formulaire."""
    for key in result["data_schema"].schema:
        if key == CONF_SECTOR:
            default = key.default
            return default() if callable(default) else None
    return None


async def test_user_flow(hass: HomeAssistant) -> None:
    with patch(FLOW_SECTOR, AsyncMock(return_value="ouest")) as find:
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "user"
        assert sector_default(result) == "ouest"

        with patch(FLOW_CLIENT, AsyncMock(side_effect=DOWN)):
            result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SECTOR: "ouest"})
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": "cannot_connect"}
        # Le secteur n'est cherché qu'une fois.
        assert find.call_count == 1

        with patch(FLOW_CLIENT, AsyncMock(return_value=None)), patch(SETUP, return_value=True):
            result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_SECTOR: "ouest"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == NAME
    assert result["data"] == {}
    assert result["options"] == {**GROUP_DEFAULTS, CONF_SECTOR: "ouest", CONF_RADIUS: 500}
    assert result["options"][CONF_RINKS] is False
    assert result["options"][CONF_DOG_LICENCE] is False
    assert result["options"][CONF_TAXES] is True


async def test_user_flow_sector_not_found(hass: HomeAssistant) -> None:
    with patch(FLOW_SECTOR, AsyncMock(side_effect=DOWN)):
        result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert sector_default(result) is None


async def test_single_instance(hass: HomeAssistant, mock_entry: MockConfigEntry) -> None:
    mock_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] in ("single_instance_allowed", "already_configured")


async def test_options_flow(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()
    # Le secteur trouvé à partir de l'adresse est gardé dans les options.
    assert mock_entry.options == {CONF_SECTOR: "est"}

    result = await hass.config_entries.options.async_init(mock_entry.entry_id)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "init"
    # Les groupes d'une entrée d'avant les groupes sont proposés avec leurs valeurs par défaut.
    suggested = {key.schema: key.default() for key in result["data_schema"].schema if callable(key.default)}
    assert suggested[CONF_TAXES] is True
    assert suggested[CONF_RINKS] is False
    choice = {
        **GROUP_DEFAULTS,
        CONF_RINKS: True,
        CONF_SECTOR: "ouest",
        CONF_RADIUS: 1000,
        CONF_CIVIC_PARITY: "impair",
        CONF_WATERING_SYSTEM: "gicleurs",
    }
    result = await hass.config_entries.options.async_configure(result["flow_id"], choice)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_entry.options == choice

    # Rechargée avec les nouvelles options.
    data = mock_entry.runtime_data
    assert data.calendar.sector == "ouest"
    assert data.alerts.radius == 1000
    assert data.rinks is not None
    assert mock_sources.rinks.call_count == 1


async def test_options_without_sector(
    hass: HomeAssistant, mock_entry: MockConfigEntry, mock_read: AsyncMock, mock_sources: SimpleNamespace
) -> None:
    """Sans les collectes, le secteur n'est pas demandé."""
    mock_sources.sector.return_value = None
    mock_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(mock_entry.entry_id)
    choice = {**GROUP_DEFAULTS, CONF_COLLECTIONS: False, CONF_ALERTS: False, CONF_RADIUS: 500}
    result = await hass.config_entries.options.async_configure(result["flow_id"], choice)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert CONF_SECTOR not in mock_entry.options
    assert mock_entry.runtime_data.alerts is None
