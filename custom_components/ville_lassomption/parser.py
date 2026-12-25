"""Logique pure : lire l'avis de la page d'accueil et décider si le stationnement de nuit est permis.

Ce module n'importe pas Home Assistant, pour pouvoir le tester seul.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
import html
import json
import re
import unicodedata

STATUS_ALLOWED = "permis"
STATUS_FORBIDDEN = "interdit"

SOURCE_NOTICE = "avis"
SOURCE_NOTICE_NO_DATE = "avis_sans_date"
SOURCE_DEFAULT = "defaut"
SOURCE_OFF_SEASON = "hors_saison"

# Stationnement de nuit interdit de minuit à 6 h, du 15 novembre au 1er avril.
# Une « nuit » porte la date du soir où elle commence : la nuit du 31 mars finit le 1er avril.
SEASON_START = (11, 15)
SEASON_END = (3, 31)
NIGHT_ENDS_AT = time(6, 0)
BOM = chr(0xFEFF)

MONTHS = {
    "JANVIER": 1,
    "FEVRIER": 2,
    "MARS": 3,
    "AVRIL": 4,
    "MAI": 5,
    "JUIN": 6,
    "JUILLET": 7,
    "AOUT": 8,
    "SEPTEMBRE": 9,
    "OCTOBRE": 10,
    "NOVEMBRE": 11,
    "DECEMBRE": 12,
}
MONTH_NAMES = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)
_MONTH_RE = "|".join(MONTHS)
_WEEKDAY_RE = r"(?:(?:LUNDI|MARDI|MERCREDI|JEUDI|VENDREDI|SAMEDI|DIMANCHE)\s+)?"
_NIGHT_RE = re.compile(
    rf"\bDU\s+{_WEEKDAY_RE}(\d{{1,2}})(?:ER)?(?:\s*({_MONTH_RE})(?:\s+\d{{4}})?)?"
    rf"\s+AU\s+{_WEEKDAY_RE}(\d{{1,2}})(?:ER)?\s*({_MONTH_RE})\b"
)
# « non permis », « n'est pas permis », « n'est pas encore permis ».
_NOT_ALLOWED_RE = re.compile(r"\b(?:NON|PAS|PLUS|AUCUNEMENT)[\s-]+(?:\w+\s+){0,2}?PERMIS\b")
# Une plage plus longue rappelle la règle d'hiver (du 15 novembre au 1er avril), pas des nuits précises.
MAX_NOTICE_NIGHTS = 21


@dataclass(frozen=True)
class Notice:
    """L'avis affiché dans le pop-up de la page d'accueil de la Ville."""

    title: str
    text: str
    color: str | None = None
    image: str | None = None

    @property
    def normalized(self) -> str:
        """Titre et texte en majuscules, sans accents."""
        return normalize(f"{self.title} {self.text}")

    @property
    def is_parking(self) -> bool:
        """Vrai si l'avis parle du stationnement."""
        return "STATIONNEMENT" in self.normalized

    @property
    def parking_status(self) -> str | None:
        """Retourne permis, interdit, ou None si l'avis ne dit ni l'un ni l'autre."""
        words, negations = _NOT_ALLOWED_RE.subn(" ", self.normalized)
        allowed = re.search(r"\bPERMIS\b", words) is not None
        forbidden = negations > 0 or re.search(r"\bINTERDIT\b", words) is not None
        if allowed == forbidden:
            return None
        return STATUS_ALLOWED if allowed else STATUS_FORBIDDEN


@dataclass(frozen=True)
class ParkingState:
    """Ce que Home Assistant affiche."""

    status: str
    source: str
    night: date
    notice_night: date | None = None
    notice: Notice | None = field(default=None, compare=False)

    @property
    def allowed(self) -> bool:
        """Vrai si le stationnement dans la rue est permis pour la nuit."""
        return self.status == STATUS_ALLOWED

    @property
    def reason(self) -> str:
        """Pourquoi cet état, en une phrase."""
        night = night_label(self.night)
        if self.source == SOURCE_OFF_SEASON:
            return "Hors saison : aucune interdiction de nuit du 1er avril au 14 novembre."
        if self.source == SOURCE_NOTICE:
            return f"Avis de la Ville pour la nuit {night} : {self.status}."
        if self.source == SOURCE_NOTICE_NO_DATE:
            return f"Avis de la Ville sans date reconnue : {self.status}."
        if self.notice_night is not None:
            return (
                f"L'avis en ligne vise la nuit {night_label(self.notice_night)}. "
                f"Aucun avis encore pour la nuit {night} : règle d'hiver, interdit de minuit à 6 h."
            )
        if self.notice is not None:
            return (
                "L'avis en ligne n'a pas de date reconnue et vaut seulement pour la nuit où il est apparu. "
                f"Aucun avis encore pour la nuit {night} : règle d'hiver, interdit de minuit à 6 h."
            )
        return f"Aucun avis de la Ville pour la nuit {night} : règle d'hiver, interdit de minuit à 6 h."


def _day(value: date) -> str:
    return "1er" if value.day == 1 else str(value.day)


def night_label(night: date) -> str:
    """La nuit en mots : « du 6 au 7 décembre » ou « du 31 décembre au 1er janvier »."""
    end = night + timedelta(days=1)
    if end.month == night.month:
        return f"du {_day(night)} au {_day(end)} {MONTH_NAMES[end.month - 1]}"
    return f"du {_day(night)} {MONTH_NAMES[night.month - 1]} au {_day(end)} {MONTH_NAMES[end.month - 1]}"


def normalize(value: str) -> str:
    """Enlève balises, entités, accents et espaces en trop, puis met en majuscules."""
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value).replace("\xa0", " ")
    value = unicodedata.normalize("NFKD", value)
    value = "".join(char for char in value if not unicodedata.combining(char))
    return re.sub(r"\s+", " ", value).strip().upper()


def clean_text(value: str) -> str:
    """Texte lisible : balises enlevées, entités décodées, espaces réduits."""
    value = re.sub(r"<br\s*/?>|</div>|</p>", "\n", value, flags=re.IGNORECASE)
    value = re.sub(r"<[^>]+>", " ", value)
    value = html.unescape(value).replace("\xa0", " ")
    lines = (re.sub(r"[ \t]+", " ", line).strip() for line in value.splitlines())
    return "\n".join(line for line in lines if line)


def parse_response(body: str) -> Notice | None:
    """Lit la réponse de l'adresse du pop-up. None quand aucun pop-up n'est publié."""
    body = body.lstrip(BOM).strip()
    if not body:
        return None
    data = json.loads(body)
    if not isinstance(data, dict) or not (data.get("titre") or data.get("texte")):
        return None
    return Notice(
        title=clean_text(str(data.get("titre") or "")),
        text=clean_text(str(data.get("texte") or "")),
        color=data.get("color") or None,
        image=data.get("image") or None,
    )


def current_night(now: datetime) -> date:
    """La nuit à venir ou en cours, nommée d'après son premier soir."""
    if now.time() < NIGHT_ENDS_AT:
        return now.date() - timedelta(days=1)
    return now.date()


def in_season(night: date) -> bool:
    """Vrai si la nuit tombe dans la période d'interdiction d'hiver."""
    key = (night.month, night.day)
    return key >= SEASON_START or key <= SEASON_END


def _nearest_date(month: int, day: int, now: datetime) -> date | None:
    """Ce jour et ce mois, dans l'année la plus proche de maintenant."""
    found: list[date] = []
    for year in (now.year - 1, now.year, now.year + 1):
        try:
            found.append(date(year, month, day))
        except ValueError:
            continue
    return min(found, key=lambda day: abs(day - now.date()), default=None)


def notice_nights(notice: Notice, now: datetime) -> list[tuple[date, date]]:
    """Première et dernière nuit de chaque plage nommée dans l'avis.

    « Du 6 au 7 décembre » est une seule nuit; « du 24 au 27 décembre » en fait trois.
    """
    ranges: list[tuple[date, date]] = []
    for start_day, start_month, end_day, end_month in _NIGHT_RE.findall(notice.normalized):
        last_month = MONTHS[end_month]
        if start_month:
            month = MONTHS[start_month]
        elif int(start_day) > int(end_day):
            # « Du 31 au 1er janvier » commence le mois d'avant.
            month = (last_month - 2) % 12 + 1
        else:
            month = last_month
        first = _nearest_date(month, int(start_day), now)
        if first is None:
            continue
        try:
            end = date(first.year + (last_month < month), last_month, int(end_day))
        except ValueError:
            end = first
        nights = (end - first).days
        if not 1 <= nights <= MAX_NOTICE_NIGHTS:
            nights = 1
        ranges.append((first, first + timedelta(days=nights - 1)))
    return ranges


def notice_night(notice: Notice, now: datetime) -> date | None:
    """La nuit en cours si l'avis la vise, sinon la première nuit nommée. None sans date reconnue."""
    ranges = notice_nights(notice, now)
    night = current_night(now)
    if any(first <= night <= last for first, last in ranges):
        return night
    return ranges[0][0] if ranges else None


def parking_state(notice: Notice | None, now: datetime, first_seen: datetime | None = None) -> ParkingState:
    """Décide si le stationnement de nuit est permis pour la nuit en cours.

    `first_seen` est l'heure locale où cet avis est apparu : sans date reconnue, il vaut pour cette nuit-là.
    """
    night = current_night(now)
    if not in_season(night):
        return ParkingState(STATUS_ALLOWED, SOURCE_OFF_SEASON, night)

    if notice is not None and notice.is_parking and (status := notice.parking_status):
        named = notice_night(notice, now)
        if named == night:
            return ParkingState(status, SOURCE_NOTICE, night, named, notice)
        if named is None and (first_seen is None or current_night(first_seen) == night):
            return ParkingState(status, SOURCE_NOTICE_NO_DATE, night, None, notice)
        # Un avis pour une autre nuit (celui de la veille, avant 16 h 30) ne compte pas.
        return ParkingState(STATUS_FORBIDDEN, SOURCE_DEFAULT, night, named, notice)

    return ParkingState(STATUS_FORBIDDEN, SOURCE_DEFAULT, night)
