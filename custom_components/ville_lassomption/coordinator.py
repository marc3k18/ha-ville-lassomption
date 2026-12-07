"""Interrogation du site de la Ville."""

from __future__ import annotations

from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import Reading, VilleLAssomptionClient, VilleLAssomptionError
from .const import DOMAIN, ISSUE_BAD_ANSWER, RESULT_BAD_ANSWER, UPDATE_INTERVAL
from .parser import Notice, ParkingState, parking_state

_LOGGER = logging.getLogger(__name__)

type VilleLAssomptionConfigEntry = ConfigEntry[VilleLAssomptionCoordinator]


class VilleLAssomptionCoordinator(DataUpdateCoordinator[Notice | None]):
    """Lit l'avis de la page d'accueil aux 15 minutes et garde le détail de chaque lecture."""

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
        self.last_reading: Reading | None = None
        self.last_attempt: datetime | None = None
        self.last_success: datetime | None = None

    async def _async_update_data(self) -> Notice | None:
        """Va chercher l'avis."""
        self.last_attempt = dt_util.utcnow()
        try:
            reading = await self.client.async_read()
        except VilleLAssomptionError as err:
            self.last_reading = err.reading
            self._update_issue(err.reading)
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key=err.reading.result,
                translation_placeholders={"error": err.reading.error or ""},
            ) from err
        self.last_reading = reading
        self.last_success = self.last_attempt
        self._update_issue(reading)
        return reading.notice

    def _update_issue(self, reading: Reading) -> None:
        """Avis de réparation tant que la Ville répond dans un format inconnu."""
        if reading.result == RESULT_BAD_ANSWER:
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                ISSUE_BAD_ANSWER,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key=ISSUE_BAD_ANSWER,
            )
        else:
            ir.async_delete_issue(self.hass, DOMAIN, ISSUE_BAD_ANSWER)

    @property
    def next_attempt(self) -> datetime | None:
        """Heure prévue de la prochaine lecture."""
        if self.last_attempt is None or self.update_interval is None:
            return None
        return self.last_attempt + self.update_interval

    @property
    def parking(self) -> ParkingState:
        """Décision de stationnement pour la nuit en cours."""
        return parking_state(self.data, dt_util.now())
