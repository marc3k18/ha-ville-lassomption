"""Règles fixes et heures publiées : arrosage, écoparc et compteur d'eau."""

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from custom_components.ville_lassomption.city import (
    EcoparcHours,
    in_watering_season,
    next_watering_period,
    parse_ecoparc,
    water_meter_events,
    watering_ban,
    watering_day,
    watering_periods,
)

from .conftest import ECOPARC, ECOPARC_PAGE

TZ = ZoneInfo("America/Toronto")


def test_watering_season_and_days() -> None:
    assert not in_watering_season(date(2027, 4, 30))
    assert in_watering_season(date(2027, 5, 1))
    assert in_watering_season(date(2027, 9, 15))
    assert not in_watering_season(date(2027, 9, 16))
    assert watering_day(date(2027, 6, 2), "pair")
    assert not watering_day(date(2027, 6, 2), "impair")
    assert watering_day(date(2027, 6, 3), "impair")
    assert not watering_day(date(2026, 12, 8), "pair")


def test_watering_periods() -> None:
    assert watering_periods(date(2027, 6, 2), "pair", "boyau", TZ) == [
        (datetime(2027, 6, 2, 6, tzinfo=TZ), datetime(2027, 6, 2, 8, tzinfo=TZ)),
        (datetime(2027, 6, 2, 19, tzinfo=TZ), datetime(2027, 6, 2, 22, tzinfo=TZ)),
    ]
    # Gicleurs : 22 h à minuit.
    assert watering_periods(date(2027, 6, 2), "pair", "gicleurs", TZ)[1] == (
        datetime(2027, 6, 2, 22, tzinfo=TZ),
        datetime(2027, 6, 3, tzinfo=TZ),
    )
    assert watering_periods(date(2027, 6, 3), "pair", "boyau", TZ) == []


def test_next_watering_period() -> None:
    # Hors saison : la première période de mai.
    assert next_watering_period(datetime(2026, 12, 7, 3, tzinfo=TZ), "pair", "boyau", TZ) == (
        datetime(2027, 5, 2, 6, tzinfo=TZ),
        datetime(2027, 5, 2, 8, tzinfo=TZ),
    )
    # Pendant une période : la période en cours.
    assert next_watering_period(datetime(2027, 6, 2, 20, tzinfo=TZ), "pair", "boyau", TZ) == (
        datetime(2027, 6, 2, 19, tzinfo=TZ),
        datetime(2027, 6, 2, 22, tzinfo=TZ),
    )


def test_watering_ban() -> None:
    assert watering_ban(["Collecte des encombrants : demain"]) is None
    assert watering_ban(["Avis : arrosage interdit jusqu'à nouvel ordre"]) == (
        "Avis : arrosage interdit jusqu'à nouvel ordre"
    )
    assert watering_ban(["Arrosage défendu en raison de la canicule"]) is not None
    assert watering_ban(["Levée de l'interdiction d'arrosage"]) is None


def test_parse_ecoparc() -> None:
    hours = parse_ecoparc(ECOPARC_PAGE)
    assert hours == ECOPARC
    assert hours.hours(date(2026, 12, 7)) is None  # lundi d'hiver
    assert hours.hours(date(2026, 12, 10)) == (time(8, 30), time(17))  # jeudi
    assert hours.hours(date(2027, 5, 4)) == (time(8, 30), time(17))  # mardi d'été
    assert hours.hours(date(2026, 12, 24)) is None
    assert hours.hours(date(2027, 1, 1)) is None
    assert hours.hours(date(2026, 12, 26)) == (time(8, 30), time(13))
    assert hours.next_period(datetime(2026, 12, 7, 3, tzinfo=TZ), TZ) == (
        datetime(2026, 12, 10, 8, 30, tzinfo=TZ),
        datetime(2026, 12, 10, 17, tzinfo=TZ),
    )
    assert len(hours.periods(date(2026, 12, 7), date(2026, 12, 13), TZ)) == 4


def test_parse_ecoparc_errors() -> None:
    with pytest.raises(ValueError, match="heures"):
        parse_ecoparc("<p>Bienvenue</p>")
    # Une saison au mois inconnu est ignorée.
    with pytest.raises(ValueError, match="heures"):
        parse_ecoparc("<h2>Du 15 avrol au 14 novembre</h2><li>Lundi : 8h30 à 17h</li>")


def test_ecoparc_outside_seasons() -> None:
    assert EcoparcHours(()).hours(date(2027, 1, 5)) is None


def test_water_meter_events() -> None:
    events = water_meter_events(2027, "page")
    assert [event.day for event in events] == [date(2027, 7, 15), date(2027, 8, 14)]
    assert events[0].url == "page"
