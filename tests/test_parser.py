"""Tests de la décision de stationnement."""

from datetime import date, datetime, time, timedelta

import pytest

from custom_components.ville_lassomption.parser import (
    SOURCE_DEFAULT,
    SOURCE_NOTICE,
    SOURCE_NOTICE_NO_DATE,
    SOURCE_OFF_SEASON,
    STATUS_ALLOWED,
    STATUS_FORBIDDEN,
    Notice,
    clean_text,
    current_night,
    in_season,
    night_label,
    normalize,
    notice_night,
    notice_nights,
    parking_state,
    parse_response,
)

from .conftest import ALLOWED_BODY, ALLOWED_NOTICE

FORBIDDEN = Notice(
    "Stationnement hivernal - INTERDIT",
    "STATIONNEMENT DE NUIT DU 31 DÉCEMBRE AU 1ER JANVIER\nINTERDIT DE MINUIT À 6 H",
)


def test_parse_real_answer() -> None:
    notice = parse_response(ALLOWED_BODY)
    assert notice is not None
    assert notice.title == "Stationnement hivernal - PERMIS"
    assert notice.text == "STATIONNEMENT DE NUIT\nDU 6 AU 7 DÉCEMBRE PERMIS DE MINUIT À 6 H"
    assert notice.color == "#618d3d"
    assert notice.image == "stationnement-hivernal-permis.png"
    assert notice.is_parking
    assert notice.parking_status == STATUS_ALLOWED


@pytest.mark.parametrize("body", ["", "  ", chr(0xFEFF), "null", "false", "[]", '{"titre":"","texte":""}'])
def test_parse_no_popup(body: str) -> None:
    assert parse_response(body) is None


def test_parse_invalid() -> None:
    with pytest.raises(ValueError):
        parse_response("<html>")


def test_normalize_and_clean() -> None:
    assert normalize("<b>Déc&eacute;mbre</b>&nbsp; à") == "DECEMBRE A"
    assert clean_text("a<br>b<br/> <div>c</div>") == "a\nb\nc"


@pytest.mark.parametrize(
    ("title", "text", "expected"),
    [
        ("Stationnement - PERMIS", "", STATUS_ALLOWED),
        ("Stationnement - INTERDIT", "", STATUS_FORBIDDEN),
        ("Stationnement", "permis et interdit", None),
        ("Stationnement", "aucun mot", None),
        ("Stationnement", "INTERDITE la nuit", None),
        ("Stationnement", "NON PERMIS", STATUS_FORBIDDEN),
        ("Stationnement", "NON-PERMIS", STATUS_FORBIDDEN),
        ("Stationnement", "Le stationnement n'est pas permis cette nuit", STATUS_FORBIDDEN),
        ("Stationnement", "Le stationnement n\u2019est pas encore permis", STATUS_FORBIDDEN),
        ("Stationnement - PERMIS", "Non permis devant une borne", None),
        ("Stationnement - PERMIS", "Cela ne s'applique pas aux rues signalées", STATUS_ALLOWED),
    ],
)
def test_parking_status(title: str, text: str, expected: str | None) -> None:
    assert Notice(title, text).parking_status == expected


@pytest.mark.parametrize(
    ("now", "night"),
    [
        ("2026-12-06T20:50", date(2026, 12, 6)),
        ("2026-12-07T05:59", date(2026, 12, 6)),
        ("2026-12-07T06:00", date(2026, 12, 7)),
    ],
)
def test_current_night(now: str, night: date) -> None:
    assert current_night(datetime.fromisoformat(now)) == night


@pytest.mark.parametrize(
    ("night", "expected"),
    [
        (date(2026, 11, 14), False),
        (date(2026, 11, 15), True),
        (date(2027, 1, 15), True),
        (date(2027, 3, 31), True),
        (date(2027, 4, 1), False),
        (date(2026, 7, 1), False),
    ],
)
def test_in_season(night: date, expected: bool) -> None:
    assert in_season(night) is expected


def test_notice_night_across_years() -> None:
    assert notice_night(FORBIDDEN, datetime(2026, 12, 31, 17)) == date(2026, 12, 31)
    assert notice_night(FORBIDDEN, datetime(2027, 1, 1, 2)) == date(2026, 12, 31)
    january = Notice("Stationnement - PERMIS", "DU 1ER AU 2 JANVIER")
    assert notice_night(january, datetime(2026, 12, 31, 23)) == date(2027, 1, 1)
    february = Notice("Stationnement", "DU 31 AU 1 FEVRIER")
    assert notice_night(february, datetime(2027, 1, 31, 20)) == date(2027, 1, 31)
    assert notice_night(Notice("Stationnement", "DU 31 FEVRIER AU 1 MARS"), datetime(2027, 2, 1)) is None
    assert notice_night(Notice("Stationnement", "ce soir"), datetime(2027, 2, 1)) is None


@pytest.mark.parametrize(
    ("text", "first", "last"),
    [
        ("DU 24 AU 27 DECEMBRE", date(2026, 12, 24), date(2026, 12, 26)),
        ("du 24 décembre au 2 janvier", date(2026, 12, 24), date(2027, 1, 1)),
        ("du 24 décembre 2026 au 2 janvier 2027", date(2026, 12, 24), date(2027, 1, 1)),
        ("du 31 au 1er janvier", date(2026, 12, 31), date(2026, 12, 31)),
        ("du jeudi 24 au vendredi 25 décembre", date(2026, 12, 24), date(2026, 12, 24)),
        # La règle d'hiver nommée dans un avis ne vaut pas pour toutes les nuits.
        ("du 15 novembre au 1er avril", date(2026, 11, 15), date(2026, 11, 15)),
        ("du 24 décembre au 31 février", date(2026, 12, 24), date(2026, 12, 24)),
    ],
)
def test_notice_nights(text: str, first: date, last: date) -> None:
    notice = Notice("Stationnement - PERMIS", text)
    assert notice_nights(notice, datetime(2026, 12, 25, 20)) == [(first, last)]
    assert parking_state(notice, datetime.combine(last, time(20))).allowed
    # L'avis vaut jusqu'à 6 h le lendemain de la dernière nuit, pas la nuit suivante.
    morning = last + timedelta(days=1)
    assert parking_state(notice, datetime.combine(morning, time(5))).allowed
    assert not parking_state(notice, datetime.combine(morning, time(20))).allowed


def test_two_ranges() -> None:
    notice = Notice("Stationnement - PERMIS", "Du 24 au 25 décembre et du 27 au 28 décembre")
    assert parking_state(notice, datetime(2026, 12, 27, 20)).allowed
    assert not parking_state(notice, datetime(2026, 12, 25, 20)).allowed


def test_notice_without_date_lasts_one_night() -> None:
    notice = Notice("Stationnement - PERMIS", "Ce soir")
    seen = datetime(2026, 12, 24, 16, 31)
    assert parking_state(notice, datetime(2026, 12, 25, 5), seen).source == SOURCE_NOTICE_NO_DATE
    later = parking_state(notice, datetime(2026, 12, 25, 20), seen)
    assert (later.status, later.source) == (STATUS_FORBIDDEN, SOURCE_DEFAULT)
    assert later.reason.startswith("L'avis en ligne n'a pas de date reconnue")


@pytest.mark.parametrize(
    ("notice", "now", "status", "source"),
    [
        (ALLOWED_NOTICE, "2026-12-06T20:50", STATUS_ALLOWED, SOURCE_NOTICE),
        (ALLOWED_NOTICE, "2026-12-07T03:00", STATUS_ALLOWED, SOURCE_NOTICE),
        # Avis de la veille, avant la publication de 16 h 30 : la règle d'hiver s'applique.
        (ALLOWED_NOTICE, "2026-12-07T10:00", STATUS_FORBIDDEN, SOURCE_DEFAULT),
        (None, "2026-12-07T20:00", STATUS_FORBIDDEN, SOURCE_DEFAULT),
        (
            Notice("Avis d'ébullition", "Faites bouillir l'eau"),
            "2026-12-07T20:00",
            STATUS_FORBIDDEN,
            SOURCE_DEFAULT,
        ),
        (Notice("Stationnement", "Rappel"), "2026-12-07T20:00", STATUS_FORBIDDEN, SOURCE_DEFAULT),
        (
            Notice("Stationnement - PERMIS", "Ce soir"),
            "2026-12-07T20:00",
            STATUS_ALLOWED,
            SOURCE_NOTICE_NO_DATE,
        ),
        (FORBIDDEN, "2027-01-01T02:00", STATUS_FORBIDDEN, SOURCE_NOTICE),
        (None, "2026-07-01T23:00", STATUS_ALLOWED, SOURCE_OFF_SEASON),
        (FORBIDDEN, "2027-04-01T23:00", STATUS_ALLOWED, SOURCE_OFF_SEASON),
    ],
)
def test_parking_state(notice: Notice | None, now: str, status: str, source: str) -> None:
    state = parking_state(notice, datetime.fromisoformat(now))
    assert state.status == status
    assert state.source == source
    assert state.allowed is (status == STATUS_ALLOWED)


@pytest.mark.parametrize(
    ("night", "label"),
    [
        (date(2026, 12, 6), "du 6 au 7 décembre"),
        (date(2026, 12, 31), "du 31 décembre au 1er janvier"),
        (date(2027, 2, 28), "du 28 février au 1er mars"),
        (date(2027, 3, 1), "du 1er au 2 mars"),
    ],
)
def test_night_label(night: date, label: str) -> None:
    assert night_label(night) == label


@pytest.mark.parametrize(
    ("notice", "now", "reason"),
    [
        (ALLOWED_NOTICE, "2026-12-06T20:50", "Avis de la Ville pour la nuit du 6 au 7 décembre : permis."),
        (
            ALLOWED_NOTICE,
            "2026-12-07T10:00",
            "L'avis en ligne vise la nuit du 6 au 7 décembre. Aucun avis encore pour la nuit du 7 au "
            "8 décembre : règle d'hiver, interdit de minuit à 6 h.",
        ),
        (
            None,
            "2026-12-07T20:00",
            "Aucun avis de la Ville pour la nuit du 7 au 8 décembre : "
            "règle d'hiver, interdit de minuit à 6 h.",
        ),
        (
            Notice("Stationnement - PERMIS", "Ce soir"),
            "2026-12-07T20:00",
            "Avis de la Ville sans date reconnue : permis.",
        ),
        (None, "2026-07-01T23:00", "Hors saison : aucune interdiction de nuit du 1er avril au 14 novembre."),
    ],
)
def test_reason(notice: Notice | None, now: str, reason: str) -> None:
    assert parking_state(notice, datetime.fromisoformat(now)).reason == reason
