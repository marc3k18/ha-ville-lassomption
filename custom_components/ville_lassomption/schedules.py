"""Entités à horaire : arrosage des pelouses, heures de l'écoparc et résumé du jour."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.util import dt as dt_util

from .city import CityEvent, french_date, water_meter_events
from .const import (
    DEVICE_ECOPARC,
    DEVICE_WATER_METER,
    DEVICE_WATERING,
    ECOPARC_URL,
    WATER_METER_FORM_URL,
    WATER_METER_URL,
    WATERING_URL,
)
from .coordinator import EcoparcCoordinator, VilleLAssomptionConfigEntry, WateringRule, french_time
from .entity import KeptDataEntity, VilleLAssomptionStaticEntity
from .summary import daily_summary, summary_text
from .timed import TimedEntity

MAX_STATE_LENGTH = 255
# Le résumé est refait à minuit et à 6 h (la nuit de stationnement change à 6 h).
SUMMARY_HOURS = (0, 6)


def _next_midnight(now: datetime) -> datetime:
    """Le prochain minuit local."""
    return dt_util.start_of_local_day(dt_util.as_local(now).date() + timedelta(days=1))


def _period_event(start: datetime, end: datetime, summary: str, url: str) -> CalendarEvent:
    """Une période (arrosage ou ouverture de l'écoparc)."""
    return CalendarEvent(start=start, end=end, summary=summary, description=url, uid=start.isoformat())


def _days(start: datetime, end: datetime) -> list[date]:
    """Les jours locaux touchés par l'intervalle."""
    first = dt_util.as_local(start).date() - timedelta(days=1)
    last = dt_util.as_local(end).date()
    return [first + timedelta(days=offset) for offset in range((last - first).days + 1)]


# Arrosage.


class WateringEntity(TimedEntity, VilleLAssomptionStaticEntity):
    """Une entité de l'arrosage : suit la règle et les interdictions lues dans l'avis ou les nouvelles."""

    def __init__(self, entry: VilleLAssomptionConfigEntry, system: str, key: str) -> None:
        """Prépare l'entité du système d'arrosage (boyau ou gicleurs)."""
        super().__init__(
            entry, f"arrosage_{system}_{key}", DEVICE_WATERING.format(system=system), f"arrosage_{key}"
        )
        self.rule: WateringRule = entry.runtime_data.watering[system]  # type: ignore[index]
        self._watched = tuple(self.rule.sources)

    def _next_change(self) -> datetime | None:
        """Début ou fin de la période, sinon minuit."""
        now = dt_util.now()
        candidates = [_next_midnight(now)]
        if (period := self.rule.next_period(now)) is not None:
            candidates += [moment for moment in period if moment > now]
        return min(candidates)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Pourquoi, la période et la règle."""
        now = dt_util.now()
        period = self.rule.next_period(now)
        return {
            "pourquoi": self.rule.reason(now),
            "interdiction": self.rule.ban(),
            "debut": period[0].isoformat() if period else None,
            "fin": period[1].isoformat() if period else None,
            "numero_civique": self.rule.parity,
            "systeme": self.rule.system,
            "heures": self.rule.hours_text(),
            "page": WATERING_URL,
        }


class WateringNowBinarySensor(WateringEntity, BinarySensorEntity):
    """Allumé pendant une période d'arrosage permise pour la maison."""

    def __init__(self, entry: VilleLAssomptionConfigEntry, system: str) -> None:
        """Prépare le capteur binaire."""
        super().__init__(entry, system, "permis_maintenant")

    @property
    def is_on(self) -> bool:
        """Vrai si l'arrosage est permis maintenant."""
        return self.rule.allowed_now(dt_util.now())


class WateringTodayBinarySensor(WateringEntity, BinarySensorEntity):
    """Allumé toute la journée quand c'est un jour d'arrosage pour la maison."""

    def __init__(self, entry: VilleLAssomptionConfigEntry, system: str) -> None:
        """Prépare le capteur binaire."""
        super().__init__(entry, system, "permis_aujourd_hui")

    @property
    def is_on(self) -> bool:
        """Vrai si c'est un jour d'arrosage sans interdiction."""
        return self.rule.allowed_today(dt_util.now().date())


class NextWateringSensor(WateringEntity, SensorEntity):
    """Début de la période d'arrosage en cours, sinon de la prochaine."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, entry: VilleLAssomptionConfigEntry, system: str) -> None:
        """Prépare le capteur."""
        super().__init__(entry, system, "prochaine_periode")

    @property
    def native_value(self) -> datetime | None:
        """Début de la période."""
        period = self.rule.next_period(dt_util.now())
        return period[0] if period else None


class WateringCalendar(WateringEntity, CalendarEntity):
    """Les périodes d'arrosage permises pour la maison, d'après la règle de la Ville."""

    def __init__(self, entry: VilleLAssomptionConfigEntry, system: str) -> None:
        """Prépare le calendrier."""
        super().__init__(entry, system, "calendrier")
        self._attr_name = None

    @property
    def event(self) -> CalendarEvent | None:
        """La période en cours, sinon la prochaine."""
        period = self.rule.next_period(dt_util.now())
        return _period_event(*period, "Arrosage permis", WATERING_URL) if period else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Les périodes entre deux moments."""
        return [
            _period_event(start, end, "Arrosage permis", WATERING_URL)
            for day in _days(start_date, end_date)
            for start, end in self.rule.periods(day)
            if start < end_date and end > start_date
        ]


# Écoparc.


class EcoparcEntity(TimedEntity, KeptDataEntity[EcoparcCoordinator]):
    """Une entité de l'écoparc : change d'état à l'ouverture et à la fermeture."""

    def __init__(self, coordinator: EcoparcCoordinator, key: str) -> None:
        """Prépare l'entité."""
        super().__init__(coordinator, key, device=DEVICE_ECOPARC)

    def _period(self) -> tuple[datetime, datetime] | None:
        """L'ouverture en cours, sinon la prochaine."""
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.next_period(dt_util.now(), dt_util.get_default_time_zone())

    def _next_change(self) -> datetime | None:
        """Ouverture ou fermeture, sinon minuit."""
        now = dt_util.now()
        candidates = [_next_midnight(now)]
        if (period := self._period()) is not None:
            candidates += [moment for moment in period if moment > now]
        return min(candidates)

    @callback
    def _handle_coordinator_update(self) -> None:
        """Nouvelles heures lues : état et prochain changement."""
        super()._handle_coordinator_update()
        self._schedule()

    def _today(self) -> str | None:
        """Les heures d'aujourd'hui en texte."""
        if self.coordinator.data is None:
            return None
        hours = self.coordinator.data.hours(dt_util.now().date())
        return f"{french_time(hours[0])} à {french_time(hours[1])}" if hours else "fermé"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Les heures d'aujourd'hui et l'ouverture visée."""
        period = self._period()
        return {
            "aujourd_hui": self._today(),
            "debut": period[0].isoformat() if period else None,
            "fin": period[1].isoformat() if period else None,
            "page": ECOPARC_URL,
        }


class EcoparcOpenBinarySensor(EcoparcEntity, BinarySensorEntity):
    """Allumé quand l'écoparc est ouvert."""

    def __init__(self, coordinator: EcoparcCoordinator) -> None:
        """Prépare le capteur binaire."""
        super().__init__(coordinator, "ecoparc_ouvert")

    @property
    def is_on(self) -> bool:
        """Vrai pendant les heures d'ouverture."""
        period = self._period()
        return period is not None and period[0] <= dt_util.now() < period[1]


class EcoparcNextOpeningSensor(EcoparcEntity, SensorEntity):
    """Début de l'ouverture en cours, sinon de la prochaine."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(self, coordinator: EcoparcCoordinator) -> None:
        """Prépare le capteur."""
        super().__init__(coordinator, "ecoparc_prochaine_ouverture")

    @property
    def native_value(self) -> datetime | None:
        """Début de l'ouverture."""
        period = self._period()
        return period[0] if period else None


class EcoparcCalendar(EcoparcEntity, CalendarEntity):
    """Les heures d'ouverture de l'écoparc."""

    def __init__(self, coordinator: EcoparcCoordinator) -> None:
        """Prépare le calendrier."""
        super().__init__(coordinator, "calendrier_ecoparc")
        self._attr_name = None

    @property
    def event(self) -> CalendarEvent | None:
        """L'ouverture en cours, sinon la prochaine."""
        period = self._period()
        return _period_event(*period, "Écoparc ouvert", ECOPARC_URL) if period else None

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Les ouvertures entre deux moments."""
        if self.coordinator.data is None:
            return []
        days = _days(start_date, end_date)
        periods = self.coordinator.data.periods(days[0], days[-1], dt_util.get_default_time_zone())
        return [
            _period_event(start, end, "Écoparc ouvert", ECOPARC_URL)
            for start, end in periods
            if start < end_date and end > start_date
        ]


# Lecture du compteur d'eau.


def next_water_meter_event(today: date) -> CityEvent:
    """La prochaine étape de la lecture du compteur d'eau, aujourd'hui comprise."""
    events = [
        event for year in (today.year, today.year + 1) for event in water_meter_events(year, WATER_METER_URL)
    ]
    return next(event for event in events if event.day >= today)


class WaterMeterSensor(TimedEntity, VilleLAssomptionStaticEntity, SensorEntity):
    """Nombre de jours avant la prochaine étape de la lecture annuelle du compteur d'eau."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_suggested_display_precision = 0

    def __init__(self, entry: VilleLAssomptionConfigEntry) -> None:
        """Prépare le capteur."""
        super().__init__(entry, "compteur_eau_prochaine_etape", DEVICE_WATER_METER)

    def _next_change(self) -> datetime | None:
        """À minuit."""
        return _next_midnight(dt_util.now())

    @property
    def native_value(self) -> int:
        """Jours avant la prochaine étape."""
        today = dt_util.now().date()
        return (next_water_meter_event(today).day - today).days

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """L'étape, la date et le formulaire."""
        event = next_water_meter_event(dt_util.now().date())
        return {
            "date": event.day.isoformat(),
            "jour": french_date(event.day),
            "titre": event.title,
            "formulaire": WATER_METER_FORM_URL,
            "page": WATER_METER_URL,
        }


# Résumé du jour.


class SummarySensor(TimedEntity, VilleLAssomptionStaticEntity, SensorEntity):
    """Le résumé du jour : l'état compte les sujets, l'attribut texte est prêt pour une notification."""

    _unrecorded_attributes = frozenset({"texte", "lignes"})

    def __init__(self, entry: VilleLAssomptionConfigEntry) -> None:
        """Prépare le capteur."""
        super().__init__(entry, "resume_du_jour", None)
        self._data = entry.runtime_data
        self._watched = tuple(self._data.sources)

    def _next_change(self) -> datetime | None:
        """Minuit ou 6 h."""
        now = dt_util.now()
        today = now.date()
        moments = [
            dt_util.start_of_local_day(day).replace(hour=hour) if hour else dt_util.start_of_local_day(day)
            for day in (today, today + timedelta(days=1))
            for hour in SUMMARY_HOURS
        ]
        return min(moment for moment in moments if moment > now)

    @property
    def native_value(self) -> str:
        """Ex. : « 3 sujets aujourd'hui »."""
        count = len(daily_summary(self._data))
        if count == 0:
            return "Rien de spécial aujourd'hui"
        return f"{count} sujet{'s' if count > 1 else ''} aujourd'hui"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Le texte complet et chaque ligne."""
        lines = daily_summary(self._data)
        return {"texte": summary_text(lines), "lignes": lines}
