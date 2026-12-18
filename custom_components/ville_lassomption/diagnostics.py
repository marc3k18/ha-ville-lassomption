"""Diagnostics.

Les données viennent du site public de la Ville, mais certaines disent où est la maison :
le numéro civique choisi dans les options, et la distance de chaque alerte (des points publics
de la carte Info-Travaux). Ces clés sont masquées, car le fichier peut être joint à un sujet public.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from .const import CONF_MY_CIVIC
from .coordinator import VilleLAssomptionConfigEntry

# Ce qui permettrait de retrouver la maison.
TO_REDACT = {CONF_MY_CIVIC, "distance_m", "in_zone"}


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
    return async_redact_data(
        {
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
        },
        TO_REDACT,
    )
