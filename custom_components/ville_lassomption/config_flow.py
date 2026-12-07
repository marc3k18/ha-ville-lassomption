"""Configuration : une seule entrée, après avoir vérifié que le site de la Ville répond."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import VilleLAssomptionClient, VilleLAssomptionError
from .const import DOMAIN, NAME


class VilleLAssomptionConfigFlow(ConfigFlow, domain=DOMAIN):
    """Ajoute la Ville de L'Assomption."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirmation, puis test de connexion."""
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()

        errors: dict[str, str] = {}
        if user_input is not None:
            client = VilleLAssomptionClient(async_get_clientsession(self.hass))
            try:
                await client.async_get_notice()
            except VilleLAssomptionError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_create_entry(title=NAME, data={})

        return self.async_show_form(step_id="user", errors=errors)
