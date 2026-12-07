"""Diagnostics. Tout ce qui est ici vient du site public de la Ville."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import VilleLAssomptionConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VilleLAssomptionConfigEntry
) -> dict[str, Any]:
    """Dernier avis et décision."""
    coordinator = entry.runtime_data
    state = coordinator.parking
    return {
        "last_update_success": coordinator.last_update_success,
        "notice": asdict(coordinator.data) if coordinator.data else None,
        "parking": {
            "status": state.status,
            "source": state.source,
            "night": state.night.isoformat(),
            "notice_night": state.notice_night.isoformat() if state.notice_night else None,
        },
    }
