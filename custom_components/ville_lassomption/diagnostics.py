"""Diagnostics. Tout ce qui est ici vient du site public de la Ville : rien à masquer."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import VilleLAssomptionConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VilleLAssomptionConfigEntry
) -> dict[str, Any]:
    """Dernière lecture du site, avis et décision."""
    coordinator = entry.runtime_data
    state = coordinator.parking
    reading = coordinator.last_reading
    return {
        "last_update_success": coordinator.last_update_success,
        "last_attempt": coordinator.last_attempt.isoformat() if coordinator.last_attempt else None,
        "last_success": coordinator.last_success.isoformat() if coordinator.last_success else None,
        "next_attempt": coordinator.next_attempt.isoformat() if coordinator.next_attempt else None,
        "reading": (
            {
                "result": reading.result,
                "http_status": reading.http_status,
                "duration_ms": reading.duration_ms,
                "error": reading.error,
                "raw": reading.raw,
            }
            if reading
            else None
        ),
        "notice": asdict(coordinator.data) if coordinator.data else None,
        "parking": {
            "status": state.status,
            "source": state.source,
            "reason": state.reason,
            "night": state.night.isoformat(),
            "notice_night": state.notice_night.isoformat() if state.notice_night else None,
        },
    }
