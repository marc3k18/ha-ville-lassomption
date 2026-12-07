"""Configuration : une seule entrée, le secteur de collecte et les options."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from .api import VilleLAssomptionClient, VilleLAssomptionError
from .const import (
    CONF_CIVIC_PARITY,
    CONF_RADIUS,
    CONF_SECTOR,
    CONF_WATERING_SYSTEM,
    DEFAULT_RADIUS,
    DOMAIN,
    GROUP_DEFAULTS,
    NAME,
    PARITIES,
    PARITY_EVEN,
    SECTORS,
    SYSTEM_HOSE,
    WATERING_SYSTEMS,
)

SECTOR_SELECTOR = SelectSelector(
    SelectSelectorConfig(options=SECTORS, translation_key=CONF_SECTOR, mode=SelectSelectorMode.LIST)
)
OPTIONS_SCHEMA = vol.Schema(
    {
        **{
            vol.Required(group, default=default): BooleanSelector()
            for group, default in GROUP_DEFAULTS.items()
        },
        vol.Optional(CONF_SECTOR): SECTOR_SELECTOR,
        vol.Required(CONF_RADIUS, default=DEFAULT_RADIUS): NumberSelector(
            NumberSelectorConfig(
                min=100, max=5000, step=50, unit_of_measurement="m", mode=NumberSelectorMode.BOX
            )
        ),
        vol.Required(CONF_CIVIC_PARITY, default=PARITY_EVEN): SelectSelector(
            SelectSelectorConfig(
                options=PARITIES, translation_key=CONF_CIVIC_PARITY, mode=SelectSelectorMode.LIST
            )
        ),
        vol.Required(CONF_WATERING_SYSTEM, default=SYSTEM_HOSE): SelectSelector(
            SelectSelectorConfig(
                options=WATERING_SYSTEMS, translation_key=CONF_WATERING_SYSTEM, mode=SelectSelectorMode.LIST
            )
        ),
    }
)


class VilleLAssomptionConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ajoute la Ville de L'Assomption."""

    VERSION = 1

    def __init__(self) -> None:
        """Prépare la configuration."""
        self._sector: str | None = None
        self._sector_searched = False

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> VilleLAssomptionOptionsFlow:
        """Les options."""
        return VilleLAssomptionOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Choix du secteur (trouvé à partir de l'adresse de la maison), puis test de connexion."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        client = VilleLAssomptionClient(async_get_clientsession(self.hass))
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await client.async_get_notice()
            except VilleLAssomptionError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(
                    title=NAME,
                    data={},
                    options={
                        **GROUP_DEFAULTS,
                        CONF_SECTOR: user_input[CONF_SECTOR],
                        CONF_RADIUS: DEFAULT_RADIUS,
                    },
                )

        if not self._sector_searched:
            self._sector_searched = True
            try:
                self._sector = await client.async_find_sector(
                    self.hass.config.latitude, self.hass.config.longitude
                )
            except VilleLAssomptionError:
                self._sector = None

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SECTOR, default=self._sector if self._sector else vol.UNDEFINED
                ): SECTOR_SELECTOR
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)


class VilleLAssomptionOptionsFlow(OptionsFlowWithReload):
    """Groupes activés, secteur de collecte et rayon des alertes."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Le seul écran des options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(OPTIONS_SCHEMA, self.config_entry.options),
        )
