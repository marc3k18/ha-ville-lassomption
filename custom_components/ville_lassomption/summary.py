"""Résumé du jour : une phrase par sujet utile aujourd'hui, selon les groupes activés."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from homeassistant.util import dt as dt_util

from .city import (
    COLLECTION_KINDS,
    KIND_BULKY,
    KIND_COMPOST,
    KIND_COUNCIL,
    KIND_GARAGE_SALE,
    KIND_GARBAGE,
    KIND_ORGANIC,
    KIND_RECYCLING,
    KIND_TREES,
    KIND_YARD,
    SEASONAL_KINDS,
    WEEKDAYS,
    dog_licence_events,
    french_date,
    in_watering_season,
    water_meter_events,
)
from .const import CONF_DOG_LICENCE, CONF_SEASONAL, CONF_WATER_METER, SYSTEM_HOSE, SYSTEM_SPRINKLER
from .coordinator import VilleLAssomptionData, french_time
from .parser import SOURCE_DEFAULT

GREETING = "Bonjour! Voici les nouvelles municipales pour aujourd'hui :"
COLLECTION_NAMES = {
    KIND_GARBAGE: "des déchets",
    KIND_RECYCLING: "du recyclage",
    KIND_ORGANIC: "des matières organiques",
    KIND_BULKY: "des encombrants",
    KIND_YARD: "du gazon et des feuilles",
}
COLLECTION_SHORT_NAMES = {
    KIND_GARBAGE: "déchets",
    KIND_RECYCLING: "recyclage",
    KIND_ORGANIC: "matières organiques",
    KIND_BULKY: "encombrants",
    KIND_YARD: "gazon et feuilles",
}
SEASONAL_NAMES = {
    KIND_GARAGE_SALE: "Ventes-débarras permises",
    KIND_TREES: "Collecte des sapins naturels",
    KIND_COMPOST: "Distribution de compost",
}
# Rappels des taxes et de la licence pour chien : à partir de ce nombre de jours avant la date.
REMINDER_DAYS = 7


def _when(day: date, today: date) -> str:
    """« aujourd'hui », « demain » ou « lundi 14 décembre »."""
    if day == today:
        return "aujourd'hui"
    if day == today + timedelta(days=1):
        return "demain"
    if (day - today).days < 7:
        return WEEKDAYS[day.weekday()]
    return french_date(day).rsplit(" ", 1)[0]


def _parking(data: VilleLAssomptionData) -> list[str]:
    if data.parking is None or not data.parking.last_update_success:
        return []
    state = data.parking.parking
    if state.source == SOURCE_DEFAULT:
        # Aucun avis pour cette nuit : la Ville peut encore lever l'interdiction, dès 16 h 30.
        return ["Stationnement de nuit interdit dans les rues cette nuit, sauf avis contraire de la Ville."]
    word = "permis" if state.allowed else "interdit"
    return [f"Stationnement de nuit {word} dans les rues cette nuit."]


def _collections(data: VilleLAssomptionData, today: date) -> list[str]:
    calendar = data.calendar
    if calendar is None or calendar.data is None:
        return []
    kinds = [kind for kind in COLLECTION_KINDS if kind in calendar.kinds and calendar.has_data_for(kind)]
    lines = [
        f"Collecte {COLLECTION_NAMES[kind]} {_when(day, today)}."
        for day in (today, today + timedelta(days=1))
        for kind in kinds
        if calendar.events_on(kind, day)
    ]
    if lines:
        return lines
    upcoming = [(event.day, kind) for kind in kinds if (event := calendar.next_event(kind, today))]
    if not upcoming:
        return []
    day = min(day for day, _kind in upcoming)
    names = [COLLECTION_SHORT_NAMES[kind] for found, kind in upcoming if found == day]
    joined = ", ".join(names[:-1]) + f" et {names[-1]}" if len(names) > 1 else names[0]
    return [f"Prochaine collecte : {joined} {_when(day, today)}."]


def _alerts(data: VilleLAssomptionData) -> list[str]:
    if data.alerts is None or data.alerts.data is None:
        return []
    near = data.alerts.near()
    if not near:
        return ["Aucune alerte Info-Travaux près de chez vous."]
    lines = [f"Alerte près de chez vous : {alert.title}." for alert in near[:3]]
    if any(alert.is_boil_notice for alert in near):
        lines.append("Un avis d'ébullition est en vigueur près de chez vous.")
    return lines


def _city(data: VilleLAssomptionData, today: date) -> list[str]:
    calendar = data.calendar
    if calendar is None or KIND_COUNCIL not in calendar.kinds:
        return []
    if not calendar.events_on(KIND_COUNCIL, today):
        return []
    return ["Séance du conseil municipal aujourd'hui."]


def _taxes(data: VilleLAssomptionData, today: date) -> list[str]:
    lines: list[str] = []
    for source in (data.taxes, data.school_tax):
        if source is None or (event := source.next_payment(today)) is None:
            continue
        if (event.day - today).days <= REMINDER_DAYS:
            lines.append(f"{event.title} {_when(event.day, today)}.")
    return lines


def _seasonal(data: VilleLAssomptionData, today: date) -> list[str]:
    calendar = data.calendar
    if calendar is None or calendar.data is None or CONF_SEASONAL not in data.groups:
        return []
    lines: list[str] = []
    for kind in SEASONAL_KINDS:
        # Une phrase par type : aujourd'hui, sinon demain (une vente-débarras dure deux jours).
        day = next((d for d in (today, today + timedelta(days=1)) if calendar.events_on(kind, d)), None)
        if day is not None:
            lines.append(f"{SEASONAL_NAMES[kind]} {_when(day, today)}.")
    return lines


def _watering(data: VilleLAssomptionData, now: datetime, today: date) -> list[str]:
    if data.watering is None or not in_watering_season(today):
        return []
    hose, sprinklers = data.watering[SYSTEM_HOSE], data.watering[SYSTEM_SPRINKLER]
    if (ban := hose.ban()) is not None:
        return [f"Arrosage interdit : {ban[:120]}"]
    if hose.is_watering_day(today):
        return [
            f"Arrosage des pelouses permis aujourd'hui : au boyau {hose.hours_text()}, "
            f"par gicleurs {sprinklers.hours_text()}."
        ]
    return ["Pas d'arrosage des pelouses aujourd'hui."]


def _ecoparc(data: VilleLAssomptionData, today: date) -> list[str]:
    if data.ecoparc is None or data.ecoparc.data is None:
        return []
    hours = data.ecoparc.data.hours(today)
    if hours is None:
        return ["Écoparc fermé aujourd'hui."]
    return [f"Écoparc ouvert aujourd'hui de {french_time(hours[0])} à {french_time(hours[1])}."]


def _beach(data: VilleLAssomptionData) -> list[str]:
    if data.beach is None or data.beach.data is None or not data.beach.data.published:
        return []
    beach = data.beach.data
    parts = [part for part in (beach.status, beach.quality_text and f"eau {beach.quality_text}") if part]
    return [f"Plage du parc Léo-Jacques : {', '.join(parts)}."]


def _dog_licence(data: VilleLAssomptionData, today: date) -> list[str]:
    if CONF_DOG_LICENCE not in data.groups:
        return []
    events = dog_licence_events(today.year, None) + dog_licence_events(today.year + 1, None)
    return [
        f"{event.title} : {_when(event.day, today)}."
        for event in events
        if 0 <= (event.day - today).days <= REMINDER_DAYS
    ][:1]


def _water_meter(data: VilleLAssomptionData, today: date) -> list[str]:
    if CONF_WATER_METER not in data.groups:
        return []
    events = water_meter_events(today.year, None)
    return [
        f"{event.title.split(' (')[0]} : {_when(event.day, today)}."
        for event in events
        if 0 <= (event.day - today).days <= REMINDER_DAYS
    ][:1]


def daily_summary(data: VilleLAssomptionData, now: datetime | None = None) -> list[str]:
    """Les phrases du résumé du jour."""
    now = now or dt_util.now()
    today = dt_util.as_local(now).date()
    return [
        *_parking(data),
        *_collections(data, today),
        *_alerts(data),
        *_city(data, today),
        *_taxes(data, today),
        *_seasonal(data, today),
        *_watering(data, now, today),
        *_ecoparc(data, today),
        *_beach(data),
        *_dog_licence(data, today),
        *_water_meter(data, today),
    ]


def summary_text(lines: list[str]) -> str:
    """Le texte complet, prêt pour une notification."""
    if not lines:
        return f"{GREETING}\nRien de spécial aujourd'hui."
    return "\n".join([GREETING, *(f"- {line}" for line in lines)])
