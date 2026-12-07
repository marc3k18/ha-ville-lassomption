"""Entités dont l'état change à heure fixe (périodes d'arrosage, heures de l'écoparc, résumé du jour)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.core import CALLBACK_TYPE, callback
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.event import async_track_point_in_time

from .coordinator import SourceCoordinator


class TimedEntity(Entity):
    """Réécrit son état au prochain changement prévu, puis prévoit le suivant."""

    _unsub_timer: CALLBACK_TYPE | None = None
    # Sources dont une mise à jour change aussi l'état (en plus de la source de l'entité, s'il y en a une).
    _watched: tuple[SourceCoordinator[Any], ...] = ()

    def _next_change(self) -> datetime | None:
        """Le prochain moment où l'état change, ou None."""
        return None

    async def async_added_to_hass(self) -> None:
        """Prévoit le premier changement et écoute les sources surveillées."""
        await super().async_added_to_hass()
        for source in self._watched:
            self.async_on_remove(source.async_add_listener(self._source_updated))
        self.async_on_remove(self._cancel_timer)
        self._schedule()

    @callback
    def _source_updated(self) -> None:
        """Une source surveillée a changé."""
        self.async_write_ha_state()
        self._schedule()

    @callback
    def _schedule(self) -> None:
        """Prévoit le prochain changement."""
        self._cancel_timer()
        if (when := self._next_change()) is not None:
            self._unsub_timer = async_track_point_in_time(self.hass, self._timer_fired, when)

    @callback
    def _timer_fired(self, _now: datetime) -> None:
        """L'heure prévue est arrivée."""
        self._unsub_timer = None
        self.async_write_ha_state()
        self._schedule()

    @callback
    def _cancel_timer(self) -> None:
        """Annule le changement prévu."""
        if self._unsub_timer is not None:
            self._unsub_timer()
            self._unsub_timer = None
