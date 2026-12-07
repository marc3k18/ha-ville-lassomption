"""Tests de la décision de stationnement."""

from datetime import date, datetime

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
    assert notice_night(Notice("Stationnement", "DU 31 AU 1 FEVRIER"), datetime(2027, 2, 1)) is None
    assert notice_night(Notice("Stationnement", "ce soir"), datetime(2027, 2, 1)) is None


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
