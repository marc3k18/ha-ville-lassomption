"""Logique pure : calendrier et collectes, nouvelles, alertes Info-Travaux, patinoires et taxes.

Ce module n'importe pas Home Assistant, pour pouvoir le tester seul.
"""

from __future__ import annotations

from dataclasses import dataclass, field as dc_field
from datetime import UTC, date, datetime, time, timedelta, tzinfo
import html
import math
import re
from typing import Any
from urllib.parse import urljoin

from .parser import MONTH_NAMES, MONTHS, normalize

SECTOR_EAST = "est"
SECTOR_WEST = "ouest"

KIND_GARBAGE = "dechets"
KIND_RECYCLING = "recyclage"
KIND_ORGANIC = "organiques"
KIND_BULKY = "encombrants"
KIND_YARD = "gazon_feuilles"
KIND_COUNCIL = "conseil"
KIND_ACTIVITY = "activites"
COLLECTION_KINDS = (KIND_GARBAGE, KIND_RECYCLING, KIND_ORGANIC, KIND_BULKY, KIND_YARD)
CALENDAR_KINDS = (*COLLECTION_KINDS, KIND_COUNCIL, KIND_ACTIVITY)
# Collectes faites par secteur : sans secteur connu, on ne peut rien dire.
SECTOR_KINDS = (KIND_GARBAGE, KIND_BULKY)
# Événements saisonniers, repérés par leur titre parmi les activités du calendrier.
KIND_GARAGE_SALE = "vente_debarras"
KIND_TREES = "collecte_sapins"
KIND_COMPOST = "distribution_compost"
SEASONAL_KINDS = (KIND_GARAGE_SALE, KIND_TREES, KIND_COMPOST)
# Rappels des versements de taxes dans le calendrier (deuxième source des échéances).
KIND_TAX_REMINDER = "rappel_taxes"
TITLE_KINDS = (*SEASONAL_KINDS, KIND_TAX_REMINDER)

WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")


def clean_text(value: str) -> str:
    """Enlève balises et entités, et ramène les espaces à un seul."""
    value = html.unescape(re.sub(r"<[^>]+>", " ", value)).replace("\xa0", " ")
    return re.sub(r"\s+", " ", value).strip()


def html_to_text(value: str) -> str:
    """Texte lisible d'un bout de HTML : un paragraphe par ligne."""
    value = re.sub(r"(?i)<br\s*/?>|</(?:div|p|li|h\d)>", "\n", value)
    value = html.unescape(re.sub(r"<[^>]+>", "", value)).replace("\xa0", " ")
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in value.split("\n")]
    text = "\n".join(lines)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def french_date(day: date) -> str:
    """Ex. : « mardi 8 décembre 2026 »."""
    number = "1er" if day.day == 1 else str(day.day)
    return f"{WEEKDAYS[day.weekday()]} {number} {MONTH_NAMES[day.month - 1]} {day.year}"


def french_datetime(moment: datetime, tz: tzinfo) -> str:
    """Ex. : « 2 décembre 2026 à 18 h 00 »."""
    local = moment.astimezone(tz)
    number = "1er" if local.day == 1 else str(local.day)
    return f"{number} {MONTH_NAMES[local.month - 1]} {local.year} à {local.hour} h {local.minute:02d}"


# Calendrier de la Ville.


@dataclass(frozen=True)
class CityEvent:
    """Une case du calendrier de la Ville."""

    day: date
    title: str
    url: str | None
    kind: str
    sector: str | None = None

    def applies_to(self, sector: str | None) -> bool:
        """Vrai si l'événement touche ce secteur (ou tous les secteurs)."""
        return self.sector is None or self.sector == sector


def classify(title: str) -> tuple[str, str | None]:
    """Type d'événement et secteur visé, d'après le titre."""
    text = normalize(title)
    sector = None
    if "SECTEUR EST" in text:
        sector = SECTOR_EAST
    elif "SECTEUR OUEST" in text:
        sector = SECTOR_WEST
    if "COLLECTE" in text:
        for words, kind in (
            (("GAZON", "FEUILLE"), KIND_YARD),
            (("ENCOMBRANT",), KIND_BULKY),
            (("DECHET", "ORDURE"), KIND_GARBAGE),
            (("RECYCL",), KIND_RECYCLING),
            (("ORGANIQUE", "COMPOST"), KIND_ORGANIC),
        ):
            if any(word in text for word in words):
                return kind, sector
    if "SEANCE" in text and "CONSEIL" in text:
        return KIND_COUNCIL, None
    return KIND_ACTIVITY, None


def title_kind(title: str) -> str | None:
    """Événement saisonnier ou rappel de taxes, d'après le titre (None pour les autres)."""
    text = normalize(title)
    if "DEBARRAS" in text:
        return KIND_GARAGE_SALE
    if "SAPIN" in text and ("COLLECTE" in text or "RAMASSAGE" in text):
        return KIND_TREES
    if "COMPOST" in text and "DISTRIBUTION" in text:
        return KIND_COMPOST
    if "VERSEMENT" in text and "TAXES MUNICIPALES" in text:
        return KIND_TAX_REMINDER
    return None


_BOX_RE = re.compile(
    r"<span>\s*(\d{1,2})\s*</span>(?:&nbsp;|\s)*([^<]*?)\s*</h2>.*?"
    r"<h5>\s*<a[^>]*?href=\"([^\"]*)\"[^>]*>(.*?)</a>",
    re.S,
)


def parse_calendar(page: str, year: int, month: int) -> list[CityEvent]:
    """Événements d'une page mensuelle du calendrier (calendrier/MM-AAAA/)."""
    if "wrap-calendar" not in page:
        raise ValueError("La page du calendrier n'a pas la liste des événements")
    events: list[CityEvent] = []
    for box in page.split('class="calendarbox"')[1:]:
        match = _BOX_RE.search(box)
        if match is None:
            continue
        box_month = MONTHS.get(normalize(match[2]), month)
        box_year = year
        if box_month - month > 6:
            box_year -= 1
        elif month - box_month > 6:
            box_year += 1
        try:
            day = date(box_year, box_month, int(match[1]))
        except ValueError:
            continue
        title = clean_text(match[4])
        url = html.unescape(match[3]).rstrip("?") or None
        kind, sector = classify(title)
        events.append(CityEvent(day, title, url, kind, sector))
    return events


# Taxes municipales et licence pour chien.

KIND_TAX_PAYMENT = "versement_taxes"
KIND_TAX_MAILING = "envoi_taxes"
KIND_DOG_LICENCE = "licence_chien"

_INSTALLMENT_RE = re.compile(r"\b(\d)\s*(?:ER|E|EME|IEME)\s*VERSEMENT\s*:\s*(.*?\d{4})")
_ORDINAL_RE = re.compile(r"\b(\d)\s*(?:ER|E|EME|IEME)\s*VERSEMENT\b")
_SCHOOL_MAILING_RE = re.compile(r"MISE A LA POSTE DU COMPTE DE TAXE SCOLAIRE[^:]*:\s*(.*?\d{4})")
_MAILING_RE = re.compile(r"MISE A LA POSTE DES COMPTES DE TAXES\s*:\s*(.*\d{4})")


def _ordinal(number: int) -> str:
    """Ex. : « 1er », « 2e »."""
    return "1er" if number == 1 else f"{number}e"


def parse_taxes(page: str, url: str | None) -> list[CityEvent]:
    """Échéances des versements et envoi des comptes, sur la page Paiement de taxes."""
    events: list[CityEvent] = []
    for line in html_to_text(page).split("\n"):
        text = normalize(line)
        if match := _INSTALLMENT_RE.search(text):
            day = parse_french_date(match[2])
            if day is not None:
                title = f"Taxes municipales : {_ordinal(int(match[1]))} versement"
                events.append(CityEvent(day, title, url, KIND_TAX_PAYMENT))
        elif match := _MAILING_RE.search(text):
            day = parse_french_date(match[1])
            if day is not None:
                events.append(CityEvent(day, "Taxes municipales : envoi des comptes", url, KIND_TAX_MAILING))
    if not any(event.kind == KIND_TAX_PAYMENT for event in events):
        raise ValueError("La page des taxes n'a pas de date de versement")
    return sorted(events, key=lambda event: event.day)


def tax_reminders(events: list[CityEvent]) -> list[CityEvent]:
    """Les rappels de versements du calendrier, en échéances (« Taxes municipales : 2e versement »)."""
    found: list[CityEvent] = []
    for event in events:
        if title_kind(event.title) != KIND_TAX_REMINDER:
            continue
        match = _ORDINAL_RE.search(normalize(event.title))
        title = (
            f"Taxes municipales : {_ordinal(int(match[1]))} versement"
            if match
            else "Taxes municipales : versement"
        )
        found.append(CityEvent(event.day, title, event.url, KIND_TAX_PAYMENT))
    return found


def merge_tax_events(page: list[CityEvent], reminders: list[CityEvent]) -> list[CityEvent]:
    """Les échéances de la page, plus celles du calendrier que la page n'a pas (même jour, même versement)."""
    days = {event.day for event in page if event.kind == KIND_TAX_PAYMENT}
    merged = [*page, *(event for event in reminders if event.day not in days)]
    return sorted(merged, key=lambda event: event.day)


# Taxe scolaire : Centre de services scolaire des Affluents (pas la Ville).

KIND_SCHOOL_TAX_PAYMENT = "versement_taxe_scolaire"
KIND_SCHOOL_TAX_MAILING = "envoi_taxe_scolaire"


def parse_school_taxes(page: str, url: str | None) -> list[CityEvent]:
    """Échéances et envoi du compte, sur la page Taxe scolaire du Centre de services scolaire."""
    events: list[CityEvent] = []
    for line in html_to_text(page).split("\n"):
        text = normalize(line)
        if match := _INSTALLMENT_RE.search(text):
            day = parse_french_date(match[2])
            if day is not None:
                title = f"Taxe scolaire : {_ordinal(int(match[1]))} versement"
                events.append(CityEvent(day, title, url, KIND_SCHOOL_TAX_PAYMENT))
        elif match := _SCHOOL_MAILING_RE.search(text):
            day = parse_french_date(match[1])
            if day is not None:
                events.append(CityEvent(day, "Taxe scolaire : envoi du compte", url, KIND_SCHOOL_TAX_MAILING))
    if not any(event.kind == KIND_SCHOOL_TAX_PAYMENT for event in events):
        raise ValueError("La page de la taxe scolaire n'a pas de date de versement")
    return sorted(set(events), key=lambda event: (event.day, event.title))


def dog_licence_events(year: int, url: str | None) -> list[CityEvent]:
    """Règle fixe de la Ville : renouvellement le 1er janvier, prix doublé à partir du 1er mars."""
    last_day = date(year, 3, 1) - timedelta(days=1)
    return [
        CityEvent(date(year, 1, 1), "Licence pour chien : renouvellement", url, KIND_DOG_LICENCE),
        CityEvent(last_day, "Licence pour chien : dernier jour au prix normal", url, KIND_DOG_LICENCE),
    ]


KIND_WATER_METER = "compteur_eau"


def water_meter_events(year: int, url: str | None) -> list[CityEvent]:
    """Règle de la Ville : demande de lecture vers la mi-juillet, à retourner dans les 30 jours."""
    request = date(year, 7, 15)
    return [
        CityEvent(
            request, "Compteur d'eau : demande de lecture annuelle (vers cette date)", url, KIND_WATER_METER
        ),
        CityEvent(
            request + timedelta(days=30),
            "Compteur d'eau : retourner la lecture (30 jours après la demande)",
            url,
            KIND_WATER_METER,
        ),
    ]


# Arrosage des pelouses (règlement 293-2022, page Arrosage des pelouses) : règle fixe.

WATERING_SEASON = ((5, 1), (9, 15))
# Périodes permises, en heures (24 = minuit), selon le système d'arrosage.
WATERING_HOURS = {"boyau": ((6, 8), (19, 22)), "gicleurs": ((6, 8), (22, 24))}


def in_watering_season(day: date) -> bool:
    """Du 1er mai au 15 septembre."""
    start, end = WATERING_SEASON
    return start <= (day.month, day.day) <= end


def watering_day(day: date, parity: str) -> bool:
    """Jour d'arrosage : en saison, et jour pair pour un numéro civique pair (impair sinon)."""
    return in_watering_season(day) and (day.day % 2 == 0) == (parity == "pair")


def _at(day: date, hour: int, tz: tzinfo) -> datetime:
    """Heure locale d'un jour; 24 h est minuit le lendemain."""
    if hour == 24:
        return datetime.combine(day + timedelta(days=1), time(), tz)
    return datetime.combine(day, time(hour), tz)


def watering_periods(day: date, parity: str, system: str, tz: tzinfo) -> list[tuple[datetime, datetime]]:
    """Les périodes d'arrosage permises ce jour-là."""
    if not watering_day(day, parity):
        return []
    return [(_at(day, start, tz), _at(day, end, tz)) for start, end in WATERING_HOURS[system]]


def next_watering_period(
    now: datetime, parity: str, system: str, tz: tzinfo
) -> tuple[datetime, datetime] | None:
    """La période en cours, sinon la prochaine (au plus un an plus tard)."""
    today = now.astimezone(tz).date()
    for offset in range(370):
        for start, end in watering_periods(today + timedelta(days=offset), parity, system, tz):
            if end > now:
                return start, end
    return None  # pragma: no cover


def watering_ban(texts: list[str]) -> str | None:
    """Le texte d'un avis ou d'une nouvelle qui interdit l'arrosage, s'il y en a un.

    Détection par mots : « arrosage » avec « interdit » ou « défendu », sauf une levée d'interdiction.
    """
    for text in texts:
        words = normalize(text)
        if "ARROSAGE" not in words or not ("INTERDI" in words or "DEFENDU" in words):
            continue
        if re.search(r"\bLEVE(E|ES)?\b", words):
            continue
        return text
    return None


# Écoparc de la MRC (page Coordonnées et horaires).

_SEASON_RE = re.compile(r"^DU (\d{1,2})(?:ER)? ([A-Z]+) AU (\d{1,2})(?:ER)? ([A-Z]+)$")
_DAY_RE = re.compile(r"^([A-Z]+)\s*\*?\s*:\s*(.+)$")
_HOURS_RE = re.compile(r"(\d{1,2})\s*H\s*(\d{2})?\s*A\s*(\d{1,2})\s*H\s*(\d{2})?")
_SPECIAL_RE = re.compile(r"^((?:\d{1,2}(?:ER)? [A-Z]+(?:,| ET)? ?)+)\s*:\s*(.+)$")
_CLOSED_RE = re.compile(r"FERME LE (.+)$")
_DATE_LIST_RE = re.compile(r"(\d{1,2})(?:\s*ER)?\b")
WEEKDAY_NAMES = {name.upper(): index for index, name in enumerate(WEEKDAYS)}


def _hours(value: str) -> tuple[time, time] | None:
    """« 8h30 à 17h » ou « Fermé »."""
    match = _HOURS_RE.search(value)
    if match is None:
        return None
    return time(int(match[1]), int(match[2] or 0)), time(int(match[3]) % 24, int(match[4] or 0))


def _month_days(value: str) -> list[tuple[int, int]]:
    """« 26 DECEMBRE ET 2 JANVIER » ou « 1ER JANVIER ET LES 24, 25 ET 31 DECEMBRE »."""
    found: list[tuple[int, int]] = []
    pending: list[int] = []
    for token in re.findall(r"\d{1,2}|[A-Z]+", value):
        if token.isdigit():
            pending.append(int(token))
        elif token in MONTHS:
            found.extend((MONTHS[token], number) for number in pending)
            pending = []
    return found


@dataclass(frozen=True)
class EcoparcSeason:
    """Une saison de l'écoparc et ses heures par jour de semaine (None : fermé)."""

    start: tuple[int, int]
    end: tuple[int, int]
    days: dict[int, tuple[time, time] | None]

    def contains(self, day: date) -> bool:
        """Vrai si le jour est dans la saison (une saison peut chevaucher le Nouvel An)."""
        key = (day.month, day.day)
        if self.start <= self.end:
            return self.start <= key <= self.end
        return key >= self.start or key <= self.end


@dataclass(frozen=True)
class EcoparcHours:
    """Les heures de l'écoparc telles que publiées par la MRC."""

    seasons: tuple[EcoparcSeason, ...]
    special: dict[tuple[int, int], tuple[time, time]] = dc_field(default_factory=dict)
    closed: frozenset[tuple[int, int]] = frozenset()

    def hours(self, day: date) -> tuple[time, time] | None:
        """Les heures d'ouverture ce jour-là, ou None si c'est fermé."""
        key = (day.month, day.day)
        if key in self.closed:
            return None
        if key in self.special:
            return self.special[key]
        for season in self.seasons:
            if season.contains(day):
                return season.days.get(day.weekday())
        return None

    def periods(self, first: date, last: date, tz: tzinfo) -> list[tuple[datetime, datetime]]:
        """Les heures d'ouverture de first à last."""
        found = []
        day = first
        while day <= last:
            if (hours := self.hours(day)) is not None:
                found.append((datetime.combine(day, hours[0], tz), datetime.combine(day, hours[1], tz)))
            day += timedelta(days=1)
        return found

    def next_period(self, now: datetime, tz: tzinfo) -> tuple[datetime, datetime] | None:
        """L'ouverture en cours, sinon la prochaine (au plus un mois plus tard)."""
        today = now.astimezone(tz).date()
        return next(
            (period for period in self.periods(today, today + timedelta(days=31), tz) if period[1] > now),
            None,
        )


def parse_ecoparc(page: str) -> EcoparcHours:
    """Les saisons, les heures spéciales et les jours fermés de la page Coordonnées et horaires."""
    seasons: list[EcoparcSeason] = []
    special: dict[tuple[int, int], tuple[time, time]] = {}
    closed: set[tuple[int, int]] = set()
    current: EcoparcSeason | None = None
    for line in html_to_text(page).split("\n"):
        text = normalize(line)
        if match := _SEASON_RE.match(text):
            if match[2] not in MONTHS or match[4] not in MONTHS:
                continue
            current = EcoparcSeason((MONTHS[match[2]], int(match[1])), (MONTHS[match[4]], int(match[3])), {})
            seasons.append(current)
        elif match := _CLOSED_RE.search(text):
            closed.update(_month_days(match[1]))
        elif (match := _SPECIAL_RE.match(text)) and (hours := _hours(match[2])):
            for key in _month_days(match[1]):
                special[key] = hours
        elif current is not None and (match := _DAY_RE.match(text)) and match[1] in WEEKDAY_NAMES:
            current.days[WEEKDAY_NAMES[match[1]]] = _hours(match[2])
    if not seasons or not any(season.days for season in seasons):
        raise ValueError("La page de l'écoparc n'a pas d'heures d'ouverture")
    return EcoparcHours(tuple(seasons), special, frozenset(closed))


# Plage du parc Léo-Jacques (récit ArcGIS « Loisirs estivaux »).

# Cote de qualité de l'eau des plages au Québec (Environnement-Plage) : A excellente à D polluée.
WATER_QUALITIES = ["a", "b", "c", "d"]


@dataclass(frozen=True)
class Beach:
    """L'état de la plage tel que la Ville l'écrit. Tout est None hors saison si rien n'est écrit."""

    status: str | None
    quality: str | None
    quality_text: str | None
    supervision: str | None
    hours: str | None
    updated: str | None
    text: str | None

    @property
    def supervised(self) -> bool:
        """Vrai quand la baignade est surveillée (la Ville écrit « surveillance terminée » hors saison)."""
        if not self.published:
            return False
        return self.supervision is None or "TERMIN" not in normalize(self.supervision)

    @property
    def published(self) -> bool:
        """Vrai si la Ville a écrit un état de la plage."""
        return self.status is not None or self.quality_text is not None


def _after(label: str, lines: list[str]) -> str | None:
    """La valeur écrite après « label : » sur une des lignes."""
    for line in lines:
        if match := re.match(rf"{label}\s*:\s*(.+)", normalize(line)):
            # Garder la casse et les accents d'origine : couper la ligne d'origine au même endroit.
            start = len(line) - len(line.lstrip())
            original = line[start:].split(":", 1)[1].strip()
            return original or match[1]
    return None


def parse_beach(data: Any) -> Beach:
    """État de la plage dans les données du récit ArcGIS."""
    if not isinstance(data, dict) or not isinstance(data.get("nodes"), dict):
        raise ValueError("Le récit ArcGIS n'a pas de contenu")
    block = None
    for node in data["nodes"].values():
        text = node.get("data", {}).get("text") if isinstance(node, dict) else None
        if isinstance(text, str) and "ETAT DE LA PLAGE" in normalize(text):
            block = html_to_text(text.replace("\n", "<br>"))
            break
    if block is None:
        return Beach(None, None, None, None, None, None, None)
    lines = [line for line in block.split("\n") if line.strip()]
    quality_text = _after("QUALITE DE L'EAU", lines)
    quality = None
    if quality_text and (match := re.match(r"([A-D])\b", normalize(quality_text))):
        quality = match[1].lower()
    supervision = next((line.strip() for line in lines if "SURVEILLANCE" in normalize(line)), None)
    return Beach(
        status=_after("ETAT DE LA PLAGE", lines),
        quality=quality,
        quality_text=quality_text,
        supervision=supervision,
        hours=_after("HORAIRE", lines),
        updated=_after("MISE A JOUR", lines),
        text=block,
    )


# Nouvelles.


@dataclass(frozen=True)
class NewsItem:
    """La dernière nouvelle publiée par la Ville."""

    title: str
    text: str
    published: date | None
    url: str | None


_NEWS_DATE_RE = re.compile(r"(\d{1,2})(?:ER)?\s+([^\s\d]+)\s+(\d{4})")


def parse_french_date(value: str) -> date | None:
    """Ex. : « Mercredi, 2 decembre 2026 »."""
    match = _NEWS_DATE_RE.search(normalize(value))
    if match is None or match[2] not in MONTHS:
        return None
    try:
        return date(int(match[3]), MONTHS[match[2]], int(match[1]))
    except ValueError:
        return None


def parse_news(page: str, base_url: str) -> NewsItem:
    """La nouvelle affichée en détail sur la page des nouvelles (la plus récente)."""
    section = re.search(r'<section class="newsdetails">(.*?)</section>', page, re.S)
    title = section and re.search(r"<h3[^>]*>(.*?)</h3>", section[1], re.S)
    if section is None or title is None:
        raise ValueError("La page des nouvelles n'a pas de nouvelle en détail")
    body = section[1][title.end() :]
    published = None
    when = re.search(r'<span class="date-news[^"]*"[^>]*>(.*?)</span>', body, re.S)
    if when is not None:
        published = parse_french_date(clean_text(when[1]))
        body = body[when.end() :]
    body = re.split(r'<a class="facebook"|<div class="clearfix">', body)[0]
    title_text = clean_text(title[1])
    url = None
    for link, name in re.findall(r'<h3>\s*<a href="([^"]+)">(.*?)</a>\s*</h3>', page, re.S):
        if clean_text(name) == title_text:
            url = urljoin(base_url, html.unescape(link))
            break
    return NewsItem(title_text, html_to_text(body), published, url)


# Alertes de la carte Info-Travaux.

TYPE_URGENT = "Travaux en urgence"
TYPE_PLANNED = "Travaux planifiés"
TYPE_PARTNERS = "Organismes publics et privés"
TYPE_EVENTS = "Événements"
TYPE_BOIL_ON = "Ébullition préventive en vigueur"
TYPE_BOIL_OFF = "Ébullition préventive terminée"

ALERT_FIELDS = (
    "globalid",
    "type_de_travaux",
    "liste_des_travaux_durgence",
    "liste_des_travaux_planifi_s",
    "liste_travaux_organismes_public",
    "adresses_vis_es",
    "lev_e_davis_d_bullition",
    "emplacement_des_travaux",
    "rue_1",
    "rue_2",
    "adresse",
    "adresse_approximative",
    "entrave_la_circulation",
    "d_tour_de_la_circulation",
    "fermeture_partielle",
    "d_but_des_travaux",
    "fin_des_travaux",
    "informations_suppl_mentaires",
    "CreationDate",
)

# Codes de la carte dont le libellé affiché est différent.
NATURE_NAMES = {
    "Aménagement du réseau cyclable": "Aménagement du réseau cyclable et piétonnier",
    "Entretien du réseau de distribution": "Entretien du réseau électrique (Hydro-Québec)",
    "Travaux sur le réseau d'utilité publique": "Travaux sur le réseau d'utilités publiques",
}
DEFAULT_LABELS = {
    TYPE_URGENT: "Travaux en urgence",
    TYPE_PLANNED: "Travaux planifiés",
    TYPE_PARTNERS: "Travaux d'un organisme public ou privé",
    TYPE_EVENTS: "Événement",
    TYPE_BOIL_ON: "Avis d'ébullition préventive",
    TYPE_BOIL_OFF: "Fin de l'avis d'ébullition",
}


@dataclass(frozen=True)
class Alert:
    """Une fiche de la carte Info-Travaux."""

    uid: str
    kind: str
    nature: str | None
    title: str
    text: str
    start: datetime | None
    end: datetime | None
    lifted: datetime | None
    created: datetime | None
    distance_m: int | None
    in_zone: bool

    @property
    def is_boil_notice(self) -> bool:
        """Vrai pour un avis d'ébullition en vigueur."""
        return self.kind == TYPE_BOIL_ON

    def is_active(self, now: datetime) -> bool:
        """Vrai tant que l'alerte n'est ni terminée ni levée."""
        if self.kind == TYPE_BOIL_OFF:
            return False
        return all(moment is None or moment > now for moment in (self.end, self.lifted))

    def is_near(self, radius: float) -> bool:
        """Vrai si la maison est dans la zone touchée ou à moins de « radius » mètres."""
        return self.in_zone or (self.distance_m is not None and self.distance_m <= radius)

    def as_dict(self, radius: float) -> dict[str, Any]:
        """Pour les attributs des entités et l'événement."""
        return {
            "titre": self.title,
            "texte": self.text,
            "type": self.kind,
            "debut": self.start.isoformat() if self.start else None,
            "fin": self.end.isoformat() if self.end else None,
            "distance_m": self.distance_m,
            "pres_de_chez_moi": self.is_near(radius),
        }


def _moment(value: Any) -> datetime | None:
    """Date ArcGIS (millisecondes depuis 1970, UTC)."""
    if not isinstance(value, int | float):
        return None
    return datetime.fromtimestamp(value / 1000, UTC)


def _features(data: Any) -> list[dict[str, Any]]:
    """Les fiches d'une réponse ArcGIS, ou ValueError si la réponse est inattendue."""
    if not isinstance(data, dict):
        raise ValueError("Réponse ArcGIS inattendue")
    if "error" in data:
        error = data["error"]
        message = error.get("message") if isinstance(error, dict) else error
        raise ValueError(f"Erreur ArcGIS : {message}")
    features = data.get("features")
    if not isinstance(features, list):
        raise ValueError("Réponse ArcGIS sans fiches")
    return [feature for feature in features if isinstance(feature, dict)]


def distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance en mètres entre deux points (formule de haversine)."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = phi2 - phi1
    dlambda = math.radians(lon2 - lon1)
    value = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(value))


def point_in_rings(lat: float, lon: float, rings: list[list[list[float]]]) -> bool:
    """Vrai si le point est dans le polygone (anneaux ArcGIS en x = longitude, y = latitude)."""
    inside = False
    for ring in rings:
        for (x1, y1, *_), (x2, y2, *_) in zip(ring, ring[1:] + ring[:1], strict=True):
            if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


def _place(attrs: dict[str, Any]) -> str | None:
    """Où ça se passe, en une ligne."""
    for key in ("adresse", "adresse_approximative"):
        if attrs.get(key):
            return str(attrs[key]).strip()
    streets = [str(attrs[key]).strip() for key in ("rue_1", "rue_2") if attrs.get(key)]
    if streets:
        return " et ".join(streets)
    if attrs.get("adresses_vis_es"):
        return str(attrs["adresses_vis_es"]).strip().splitlines()[0]
    return None


def _alert_text(attrs: dict[str, Any], kind: str, nature: str | None, tz: tzinfo) -> str:
    """Le texte complet de l'alerte, une information par ligne."""
    lines = [kind]
    if nature:
        lines.append(f"Nature : {nature}")
    place = _place(attrs)
    if place:
        lines.append(f"Lieu : {place}")
    if attrs.get("adresses_vis_es"):
        lines.append(f"Adresses visées : {str(attrs['adresses_vis_es']).strip()}")
    for key, label in (("d_but_des_travaux", "Début"), ("fin_des_travaux", "Fin")):
        moment = _moment(attrs.get(key))
        if moment:
            lines.append(f"{label} : {french_datetime(moment, tz)}")
    traffic = attrs.get("entrave_la_circulation")
    if traffic:
        partial = attrs.get("fermeture_partielle")
        detail = f" ({str(partial).replace('_', ' ').lower()})" if partial else ""
        lines.append(f"Circulation : {traffic}{detail}")
    if attrs.get("d_tour_de_la_circulation"):
        lines.append(f"Détour : {str(attrs['d_tour_de_la_circulation']).strip()}")
    lifted = _moment(attrs.get("lev_e_davis_d_bullition"))
    if lifted:
        lines.append(f"Levée de l'avis : {french_datetime(lifted, tz)}")
    if attrs.get("informations_suppl_mentaires"):
        lines.append(str(attrs["informations_suppl_mentaires"]).strip())
    return "\n".join(lines)


def parse_alerts(points: Any, zones: Any, home: tuple[float, float] | None, tz: tzinfo) -> list[Alert]:
    """Les fiches de la carte Info-Travaux, de la plus récente à la plus ancienne."""
    rings_by_alert: dict[str, list[list[list[float]]]] = {}
    for feature in _features(zones):
        parent = (feature.get("attributes") or {}).get("parentglobalid")
        rings = (feature.get("geometry") or {}).get("rings")
        if parent and rings:
            rings_by_alert.setdefault(str(parent).lower(), []).extend(rings)

    alerts: list[Alert] = []
    for feature in _features(points):
        attrs = feature.get("attributes") or {}
        uid = str(attrs.get("globalid") or "").lower()
        if not uid:
            continue
        kind = str(attrs.get("type_de_travaux") or TYPE_URGENT)
        nature = next(
            (
                NATURE_NAMES.get(attrs[key], attrs[key])
                for key in (
                    "liste_des_travaux_durgence",
                    "liste_des_travaux_planifi_s",
                    "liste_travaux_organismes_public",
                )
                if attrs.get(key)
            ),
            None,
        )
        label = nature if nature and kind in (TYPE_URGENT, TYPE_PLANNED, TYPE_PARTNERS) else None
        label = label or DEFAULT_LABELS.get(kind, kind)
        place = _place(attrs)
        title = f"{label} : {place}" if place else label

        distance = None
        in_zone = False
        geometry = feature.get("geometry") or {}
        if home is not None:
            if isinstance(geometry.get("x"), int | float) and isinstance(geometry.get("y"), int | float):
                distance = round(distance_m(home[0], home[1], geometry["y"], geometry["x"]))
            in_zone = point_in_rings(home[0], home[1], rings_by_alert.get(uid, []))

        alerts.append(
            Alert(
                uid=uid,
                kind=kind,
                nature=nature,
                title=title,
                text=_alert_text(attrs, kind, nature, tz),
                start=_moment(attrs.get("d_but_des_travaux")),
                end=_moment(attrs.get("fin_des_travaux")),
                lifted=_moment(attrs.get("lev_e_davis_d_bullition")),
                created=_moment(attrs.get("CreationDate")),
                distance_m=distance,
                in_zone=in_zone,
            )
        )
    alerts.sort(key=lambda alert: alert.created or datetime.min.replace(tzinfo=UTC), reverse=True)
    return alerts


def sector_found(data: Any) -> bool:
    """Vrai si la requête « ce point est-il dans ce secteur » a trouvé un polygone."""
    return bool(_features(data))


# Patinoires extérieures.

RINK_OPEN = "ouverte"
RINK_CLOSED = "fermee"
RINK_PASSABLE = "ouverte_passable"
RINK_CONDITIONS = [RINK_OPEN, RINK_CLOSED, RINK_PASSABLE]


@dataclass(frozen=True)
class Rink:
    """Une patinoire extérieure."""

    key: str
    name: str
    condition: str | None
    ice: str | None
    address: str | None
    sheets: str | None
    skating_hours: str | None
    hockey_hours: str | None
    comments: str | None


def _condition(value: Any) -> str | None:
    text = normalize(str(value or ""))
    if not text:
        return None
    if text.startswith("FERM"):
        return RINK_CLOSED
    if "PASSABLE" in text:
        return RINK_PASSABLE
    if text.startswith("OUVERT"):
        return RINK_OPEN
    return None


def parse_rinks(layers: dict[int, Any]) -> list[Rink]:
    """Les patinoires de chaque couche de la carte, avec un nom unique pour chacune."""
    found: list[tuple[str, str, dict[str, Any]]] = []
    for layer, data in sorted(layers.items()):
        for feature in _features(data):
            attrs = feature.get("attributes") or {}
            park = str(attrs.get("Parc") or "").strip()
            if not park or attrs.get("OBJECTID") is None:
                continue
            found.append((f"{layer}_{attrs['OBJECTID']}", park, attrs))

    rinks: list[Rink] = []
    for key, park, attrs in found:
        same_park = [item for item in found if item[1] == park]
        name = park
        if len(same_park) > 1:
            comments = str(attrs.get("Commentaires") or "").split(" - ")[0].strip()
            others = [str(item[2].get("Commentaires") or "").split(" - ")[0].strip() for item in same_park]
            if comments and others.count(comments) == 1:
                name = f"{park} ({comments.lower()})"
            else:
                name = f"{park} {[item[0] for item in same_park].index(key) + 1}"

        def text(*fields: str, values: dict[str, Any] = attrs) -> str | None:
            for field in fields:
                value = values.get(field)
                if value not in (None, ""):
                    return str(value).strip()
            return None

        rinks.append(
            Rink(
                key=key,
                name=name,
                condition=_condition(attrs.get("Condition")),
                ice=text("Etat"),
                address=text("Adresse"),
                sheets=text("Nbglace"),
                skating_hours=text("Horaire", "Horaire_patin"),
                hockey_hours=text("Horaire_hockey"),
                comments=text("Commentaires"),
            )
        )
    return rinks


# Avis publics.


@dataclass(frozen=True)
class PublicNotice:
    """Un avis public de la Ville (un PDF)."""

    day: date
    title: str
    url: str | None

    def as_dict(self) -> dict[str, Any]:
        """Pour les attributs."""
        return {"date": self.day.isoformat(), "titre": self.title, "lien": self.url}


_NOTICE_RE = re.compile(r"<li[^>]*>\s*<a[^>]*href=\"([^\"]*)\"[^>]*>(.*?)</a>", re.S)
_ISO_DAY_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})\s*\|\s*(.*)")


def parse_public_notices(page: str) -> list[PublicNotice]:
    """Les avis publics de la page Avis publics, du plus récent au plus ancien."""
    if "Avis publics publi" not in page:
        raise ValueError("La page des avis publics n'a pas la liste des avis")
    notices: list[PublicNotice] = []
    for match in _NOTICE_RE.finditer(page):
        text = clean_text(match[2])
        found = _ISO_DAY_RE.search(text)
        if found is None:
            continue
        try:
            day = date(int(found[1]), int(found[2]), int(found[3]))
        except ValueError:
            continue
        title = found[4].strip().replace(" | ", " : ")
        notices.append(PublicNotice(day, title, html.unescape(match[1]) or None))
    return sorted(notices, key=lambda notice: notice.day, reverse=True)


# Patinoire de l'étang du parc écologique (carte « Loisirs hivernaux »).

POND_RINK_NAME = "Étang du parc écologique"


def parse_pond_rink(data: Any) -> list[Rink]:
    """La patinoire de l'étang : ouverte selon le champ Ouverture, la glace selon Condition."""
    rinks: list[Rink] = []
    for feature in _features(data):
        attrs = feature.get("attributes") or {}
        if attrs.get("OBJECTID") is None:
            continue
        opened = normalize(str(attrs.get("Ouverture") or ""))
        condition = RINK_OPEN if opened.startswith("OUI") else RINK_CLOSED if opened else None
        hours = [str(attrs[key]).strip() for key in ("Horaire", "Horaire2") if attrs.get(key)]
        rinks.append(
            Rink(
                key=f"etang_{attrs['OBJECTID']}",
                name=POND_RINK_NAME,
                condition=condition,
                ice=str(attrs["Condition"]).strip() if attrs.get("Condition") else None,
                address=None,
                sheets=None,
                skating_hours=" ; ".join(hours) or None,
                hockey_hours=None,
                comments=str(attrs["Cout"]).strip() if attrs.get("Cout") else None,
            )
        )
    return rinks


# Stationnements permis la nuit l'hiver.


@dataclass(frozen=True)
class WinterLot:
    """Un terrain de la Ville où le stationnement de nuit est permis l'hiver."""

    name: str
    address: str | None
    places: int | None
    hours: str | None
    distance_m: float | None

    def as_dict(self) -> dict[str, Any]:
        """Pour les attributs."""
        return {
            "lieu": self.name,
            "adresse": self.address,
            "places": self.places,
            "heures": self.hours,
            "distance_m": round(self.distance_m) if self.distance_m is not None else None,
        }


def _int(value: Any) -> int | None:
    try:
        return int(str(value).strip())
    except TypeError, ValueError:
        return None


def parse_winter_lots(data: Any, home: tuple[float, float] | None) -> list[WinterLot]:
    """Les stationnements permis l'hiver, du plus proche de la maison au plus loin."""
    lots: list[WinterLot] = []
    for feature in _features(data):
        attrs = feature.get("attributes") or {}
        name = str(attrs.get("Lieu") or "").strip()
        if not name:
            continue
        geometry = feature.get("geometry") or {}
        distance = None
        if (
            home is not None
            and isinstance(geometry.get("x"), int | float)
            and isinstance(geometry.get("y"), int | float)
        ):
            distance = distance_m(home[0], home[1], geometry["y"], geometry["x"])
        lots.append(
            WinterLot(
                name=name,
                address=str(attrs["Adresse"]).strip() if attrs.get("Adresse") else None,
                places=_int(attrs.get("NB_places")),
                hours=str(attrs["Heures"]).strip() if attrs.get("Heures") else None,
                distance_m=distance,
            )
        )
    return sorted(lots, key=lambda lot: (lot.distance_m is None, lot.distance_m or 0.0))


# Ma propriété : rôle d'évaluation, district électoral, priorité de déneigement et zone inondable.


@dataclass(frozen=True)
class Assessment:
    """La valeur de la propriété au rôle d'évaluation (sans le nom du propriétaire)."""

    civic: int | None
    street: str | None
    address: str | None
    land: int | None
    building: int | None
    total: int | None
    previous_total: int | None
    variation_pc: float | None
    # Faux quand la maison n'a pas sa propre fiche sur la carte publique (parc, terrain partagé).
    published: bool = True


def unpublished_assessment(civic: int | None, street: str | None) -> Assessment:
    """Une maison sans fiche publique : aucune valeur plutôt que celle du lot partagé."""
    return Assessment(civic, street, None, None, None, None, None, None, published=False)


def _money(value: Any) -> int | None:
    return round(value) if isinstance(value, int | float) else None


def parse_assessment(data: Any) -> Assessment | None:
    """Le lot où se trouve la maison, ou None si aucun lot n'est trouvé."""
    for feature in _features(data):
        attrs = feature.get("attributes") or {}
        pct = attrs.get("PCT")
        return Assessment(
            civic=_int(attrs.get("No_civ")),
            street=str(attrs["Nom_voie"]).strip() if attrs.get("Nom_voie") else None,
            address=str(attrs["Adresse_im"]).strip() if attrs.get("Adresse_im") else None,
            land=_money(attrs.get("T_pre")),
            building=_money(attrs.get("B_pre")),
            total=_money(attrs.get("Imm_pre")),
            previous_total=_money(attrs.get("Imm_vig")),
            variation_pc=round(pct, 1) if isinstance(pct, int | float) else None,
        )
    return None


@dataclass(frozen=True)
class District:
    """Le district électoral de la maison et son conseiller ou sa conseillère (élu)."""

    number: int | None
    name: str
    councillor: str | None
    email: str | None
    phone: str | None


def parse_district(data: Any) -> District | None:
    """Le district où se trouve la maison."""
    for feature in _features(data):
        attrs = feature.get("attributes") or {}
        name = str(attrs.get("District") or "").strip()
        if not name:
            continue
        # « (3) Joseph-Édouard-Faribault » : le numéro est déjà dans le champ NODISTRICT.
        name = re.sub(r"^\(\d+\)\s*", "", name)
        return District(
            number=_int(attrs.get("NODISTRICT")),
            name=name,
            councillor=str(attrs["CONSEILLER"]).strip() if attrs.get("CONSEILLER") else None,
            email=str(attrs["Courriel"]).strip() if attrs.get("Courriel") else None,
            phone=str(attrs["Telephone"]).strip() if attrs.get("Telephone") else None,
        )
    return None


@dataclass(frozen=True)
class SnowPriority:
    """La priorité de déneigement de la rue de la maison (1 passe en premier)."""

    street: str
    priority: int | None
    distance_m: float


def _origin_distance(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Distance de l'origine (la maison) à un segment, en coordonnées planes."""
    (ax, ay), (bx, by) = a, b
    dx, dy = bx - ax, by - ay
    length = dx * dx + dy * dy
    t = 0.0 if length == 0 else max(0.0, min(1.0, (-ax * dx - ay * dy) / length))
    return math.hypot(ax + t * dx, ay + t * dy)


def polygon_distance_m(lat: float, lon: float, rings: list[list[list[float]]]) -> float:
    """Distance en mètres d'un point au bord d'un polygone ArcGIS (0 si le point est dedans)."""
    if point_in_rings(lat, lon, rings):
        return 0.0
    # Projection locale : assez précise à l'échelle d'une rue.
    scale_x = 111320 * math.cos(math.radians(lat))
    scale_y = 110574
    best = math.inf
    for ring in rings:
        points = [((x - lon) * scale_x, (y - lat) * scale_y) for x, y, *_ in ring]
        for a, b in zip(points, points[1:] + points[:1], strict=True):
            best = min(best, _origin_distance(a, b))
    return best


def _same_street(name: str, street: str | None) -> bool:
    """Vrai si le nom de rue de la carte (« RUE SAINT-JEAN ») est celui du rôle (« SAINT-JEAN »)."""
    if not street:
        return False
    words = normalize(name).replace("-", " ").split()
    wanted = normalize(street).replace("-", " ").split()
    return any(words[index : index + len(wanted)] == wanted for index in range(len(words)))


def parse_snow_priority(data: Any, home: tuple[float, float], street: str | None) -> SnowPriority | None:
    """La rue la plus proche de la maison, celle de l'adresse d'abord si elle est dans les environs."""
    found: list[SnowPriority] = []
    for feature in _features(data):
        attrs = feature.get("attributes") or {}
        name = str(attrs.get("Nom") or "").strip()
        rings = (feature.get("geometry") or {}).get("rings")
        if not name or not isinstance(rings, list):
            continue
        found.append(SnowPriority(name, _int(attrs.get("Priorite")), polygon_distance_m(*home, rings)))
    if not found:
        return None
    mine = [item for item in found if _same_street(item.street, street)]
    return min(mine or found, key=lambda item: item.distance_m)


@dataclass(frozen=True)
class FloodZone:
    """La maison sur la liste des propriétés en zone inondable de la Ville."""

    in_zone: bool
    risk: str | None
    address: str | None
    # « adresse » (numéro civique et rue) ou « proximite » (point de la liste le plus proche).
    match: str | None = None
    distance_m: float | None = None


_CIVIC_RE = re.compile(r"^\s*(\d+)\s+(.*)$")


def parse_flood_zone(data: Any, civic: int | None, street: str | None) -> FloodZone:
    """Cherche le numéro civique et la rue de la maison dans la liste (adresses en texte)."""
    for feature in _features(data):
        attrs = feature.get("attributes") or {}
        address = str(attrs.get("Adresse") or "").strip()
        found = _CIVIC_RE.match(address)
        if civic is None or found is None or int(found[1]) != civic:
            continue
        if not _same_street(found[2].split(",")[0], street):
            continue
        return FloodZone(True, _flood_risk(attrs), address.split(",")[0].strip(), "adresse")
    return FloodZone(False, None, None)


def _flood_risk(attrs: dict[str, Any]) -> str | None:
    """« 1-Faible » devient « Faible »."""
    risk = str(attrs.get("CategorieRisque") or "").strip() or None
    return re.sub(r"^\d+\s*-\s*", "", risk) if risk else None


def parse_flood_nearby(data: Any, home: tuple[float, float], radius: float) -> FloodZone | None:
    """Le point de la liste le plus proche de la maison, à `radius` mètres au plus, ou None."""
    lat, lon = home
    scale_x = 111320 * math.cos(math.radians(lat))
    best: tuple[float, dict[str, Any]] | None = None
    for feature in _features(data):
        geometry = feature.get("geometry") or {}
        x, y = geometry.get("x"), geometry.get("y")
        if not isinstance(x, int | float) or not isinstance(y, int | float):
            continue
        distance = math.hypot((x - lon) * scale_x, (y - lat) * 110574)
        if distance <= radius and (best is None or distance < best[0]):
            best = (distance, feature.get("attributes") or {})
    if best is None:
        return None
    distance, attrs = best
    address = str(attrs.get("Adresse") or "").split(",")[0].strip() or None
    return FloodZone(True, _flood_risk(attrs), address, "proximite", distance)


@dataclass(frozen=True)
class Property:
    """Ce que les cartes de la Ville disent de la maison."""

    assessment: Assessment | None
    district: District | None
    snow: SnowPriority | None
    flood: FloodZone | None


# Séances du conseil : vidéos et ordres du jour.


@dataclass(frozen=True)
class CouncilVideo:
    """Une vidéo d'une séance du conseil sur la chaîne YouTube de la Ville."""

    title: str
    published: date | None
    url: str | None


@dataclass(frozen=True)
class Agenda:
    """Un ordre du jour d'une séance du conseil (un PDF)."""

    day: date
    title: str
    url: str


@dataclass(frozen=True)
class Council:
    """La dernière séance en vidéo et le dernier ordre du jour publié."""

    video: CouncilVideo | None
    agendas: tuple[Agenda, ...]


_ENTRY_RE = re.compile(r"<entry>(.*?)</entry>", re.S)
_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S)
_LINK_RE = re.compile(r"<link[^>]*rel=\"alternate\"[^>]*href=\"([^\"]+)\"")
_PUBLISHED_RE = re.compile(r"<published>(\d{4})-(\d{2})-(\d{2})")


def parse_council_videos(feed: str) -> list[CouncilVideo]:
    """Les vidéos des séances du conseil du fil YouTube de la Ville, la plus récente d'abord."""
    if "<feed" not in feed:
        raise ValueError("Le fil des vidéos de la Ville est illisible")
    videos: list[CouncilVideo] = []
    for entry in _ENTRY_RE.findall(feed):
        title = _TITLE_RE.search(entry)
        if title is None:
            continue
        text = html.unescape(title[1]).strip()
        if "CONSEIL" not in normalize(text):
            continue
        link = _LINK_RE.search(entry)
        published = _PUBLISHED_RE.search(entry)
        day = None
        if published is not None:
            try:
                day = date(int(published[1]), int(published[2]), int(published[3]))
            except ValueError:
                day = None
        videos.append(CouncilVideo(text, day, html.unescape(link[1]) if link else None))
    return sorted(videos, key=lambda video: video.published or date.min, reverse=True)


_AGENDA_RE = re.compile(
    r"href=\"([^\"]*filename=oj[^\"]*)\"[^>]*>\s*Ordre du jour\s*-\s*(\d{4})-(\d{2})-(\d{2})\s*-\s*([^<]+)"
)


def parse_agendas(page: str, base_url: str) -> list[Agenda]:
    """Les ordres du jour de la page des séances, le plus récent d'abord."""
    if "Ordres du jour" not in page and "Ordre du jour" not in page:
        raise ValueError("La page des séances n'a pas les ordres du jour")
    agendas: list[Agenda] = []
    for match in _AGENDA_RE.finditer(page):
        try:
            day = date(int(match[2]), int(match[3]), int(match[4]))
        except ValueError:
            continue
        agendas.append(Agenda(day, clean_text(match[5]), urljoin(base_url, html.unescape(match[1]))))
    return sorted(agendas, key=lambda agenda: agenda.day, reverse=True)
