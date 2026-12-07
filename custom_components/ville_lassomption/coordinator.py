"""Interrogation du site de la Ville."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import VilleLAssomptionClient, VilleLAssomptionError
from .const import DOMAIN, UPDATE_INTERVAL
from .parser import Notice, ParkingState, parking_state

_LOGGER = logging.getLogger(__name__)

type VilleLAssomptionConfigEntry = ConfigEntry[VilleLAssomptionCoordinator]


class VilleLAssomptionCoordinator(DataUpdateCoordinator[Notice | None]):
    """Lit l'avis de la page d'accueil aux 15 minutes."""

    config_entry: VilleLAssomptionConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: VilleLAssomptionConfigEntry,
        client: VilleLAssomptionClient,
    ) -> None:
        """Prépare le coordinateur."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=UPDATE_INTERVAL,
            always_update=True,
        )
        self.client = client

    async def _async_update_data(self) -> Notice | None:
        """Va chercher l'avis."""
        try:
            return await self.client.async_get_notice()
        except VilleLAssomptionError as err:
            raise UpdateFailed(str(err)) from err

    @property
    def parking(self) -> ParkingState:
        """Décision de stationnement pour la nuit en cours."""
        return parking_state(self.data, dt_util.now())
