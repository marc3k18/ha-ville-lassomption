"""Diagnostics. Tout ce qui est ici vient du site public de la Ville : rien à masquer."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import VilleLAssomptionConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VilleLAssomptionConfigEntry
) -> dict[str, Any]:
    """Dernière lecture de chaque source, avis, décision et résumé des données."""
    data = entry.runtime_data
    coordinator = data.parking
    state = coordinator.parking
    calendar = data.calendar.data
    return {
        **coordinator.diagnostics(),
        "notice": asdict(coordinator.data) if coordinator.data else None,
        "parking": {
            "status": state.status,
            "source": state.source,
            "reason": state.reason,
            "night": state.night.isoformat(),
            "notice_night": state.notice_night.isoformat() if state.notice_night else None,
        },
        "options": dict(entry.options),
        "sector": data.calendar.sector,
        "sources": {source.source: source.diagnostics() for source in data.sources},
        "calendar": (
            {
                "first_month": calendar.first_month.isoformat(),
                "last_month": calendar.last_month.isoformat(),
                "events": len(calendar.events),
            }
            if calendar
            else None
        ),
        "alerts": [asdict(alert) for alert in data.alerts.data or []],
        "news": asdict(data.news.data) if data.news.data else None,
    }
