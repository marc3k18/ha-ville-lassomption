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
    parking: dict[str, Any] = {}
    if coordinator is not None:
        state = coordinator.parking
        parking = {
            **coordinator.diagnostics(),
            "notice": asdict(coordinator.data) if coordinator.data else None,
            "parking": {
                "status": state.status,
                "source": state.source,
                "reason": state.reason,
                "night": state.night.isoformat(),
                "notice_night": state.notice_night.isoformat() if state.notice_night else None,
            },
        }
    calendar = data.calendar.data if data.calendar else None
    return {
        **parking,
        "options": dict(entry.options),
        "groups": sorted(data.groups),
        "sector": data.calendar.sector if data.calendar else None,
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
        "alerts": [asdict(alert) for alert in data.alerts.data or []] if data.alerts else None,
        "news": asdict(data.news.data) if data.news and data.news.data else None,
        "taxes": [asdict(event) for event in data.taxes.events()] if data.taxes else None,
        "school_tax": [asdict(event) for event in data.school_tax.events()] if data.school_tax else None,
        "public_notices": (
            [asdict(notice) for notice in data.public_notices.data or []] if data.public_notices else None
        ),
    }
