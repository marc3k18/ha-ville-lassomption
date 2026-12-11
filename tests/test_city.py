"""Tests de la logique pure : calendrier, nouvelles, alertes et patinoires."""

from datetime import UTC, date, datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from custom_components.ville_lassomption.city import (
    KIND_ACTIVITY,
    KIND_BULKY,
    KIND_COMPOST,
    KIND_COUNCIL,
    KIND_DOG_LICENCE,
    KIND_GARAGE_SALE,
    KIND_GARBAGE,
    KIND_ORGANIC,
    KIND_RECYCLING,
    KIND_SCHOOL_TAX_MAILING,
    KIND_SCHOOL_TAX_PAYMENT,
    KIND_TAX_MAILING,
    KIND_TAX_PAYMENT,
    KIND_TAX_REMINDER,
    KIND_TREES,
    KIND_YARD,
    RINK_CLOSED,
    RINK_OPEN,
    RINK_PASSABLE,
    CityEvent,
    classify,
    clean_text,
    distance_m,
    dog_licence_events,
    french_date,
    french_datetime,
    html_to_text,
    merge_tax_events,
    parse_alerts,
    parse_assessment,
    parse_calendar,
    parse_council_videos,
    parse_district,
    parse_flood_nearby,
    parse_flood_zone,
    parse_french_date,
    parse_news,
    parse_public_notices,
    parse_rinks,
    parse_school_taxes,
    parse_snow_priority,
    parse_taxes,
    point_in_rings,
    polygon_distance_m,
    sector_found,
    tax_reminders,
    title_kind,
)

TZ = ZoneInfo("America/Toronto")
BASE = "https://www.ville.lassomption.qc.ca/"
FIXTURES = Path(__file__).parent / "fixtures"


def box(day: str, month: str, title: str, url: str = f"{BASE}page/?") -> str:
    """Une case du calendrier, comme sur le site."""
    return (
        f'<div class="calendarbox"><div class="calendarbox-header"><a href="{url}">'
        f'<h2 class="text-uppercase"><span>{day}</span>&nbsp;{month} </h2></a></div>'
        f'<div class="calendarbox-body"><h5><a href="{url}">{title}</a></h5></div></div>'
    )


def calendar_page(*boxes: str) -> str:
    """Une page mensuelle du calendrier."""
    return '<div class="wrap-calendar"><div class="row">' + "".join(boxes) + "</div></div>"


def test_text_helpers() -> None:
    assert clean_text("<b>Collecte&nbsp;des</b>   d&eacute;chets ") == "Collecte des déchets"
    assert html_to_text("<div>Un</div><div><br></div><div><br></div><p>Deux&nbsp; trois</p>") == (
        "Un\n\nDeux trois"
    )
    assert french_date(date(2026, 12, 1)) == "mardi 1er décembre 2026"
    assert french_date(date(2026, 12, 8)) == "mardi 8 décembre 2026"
    assert french_datetime(datetime(2026, 12, 1, 23, 5, tzinfo=UTC), TZ) == "1er décembre 2026 à 18 h 05"
    assert french_datetime(datetime(2026, 12, 3, 15, 0, tzinfo=UTC), TZ) == "3 décembre 2026 à 10 h 00"


@pytest.mark.parametrize(
    ("title", "kind", "sector"),
    [
        ("Collecte des déchets domestiques (secteur EST)", KIND_GARBAGE, "est"),
        ("Collecte des ordures (secteur OUEST)", KIND_GARBAGE, "ouest"),
        ("Collecte des matières recyclables", KIND_RECYCLING, None),
        ("Collecte des matières organiques", KIND_ORGANIC, None),
        ("Collecte de compost", KIND_ORGANIC, None),
        ("Collecte des encombrants (secteur EST)", KIND_BULKY, "est"),
        ("Collecte de gazon et de feuilles", KIND_YARD, None),
        ("Collecte de sang", KIND_ACTIVITY, None),
        ("Séance ordinaire du conseil municipal", KIND_COUNCIL, None),
        ("Spectacle de Noël", KIND_ACTIVITY, None),
    ],
)
def test_classify(title: str, kind: str, sector: str | None) -> None:
    assert classify(title) == (kind, sector)


def test_parse_calendar() -> None:
    page = calendar_page(
        box("05", "Janvier", "Collecte des déchets domestiques (secteur EST)"),
        box("31", "Décembre", "Collecte des matières recyclables", url=""),
        box("31", "Février", "Date impossible"),
        '<div class="calendarbox">vide</div>',
        box("14", "Janvier", "S&eacute;ance ordinaire du conseil"),
    )
    events = parse_calendar(page, 2027, 1)
    assert events == [
        CityEvent(
            date(2027, 1, 5),
            "Collecte des déchets domestiques (secteur EST)",
            f"{BASE}page/",
            KIND_GARBAGE,
            "est",
        ),
        CityEvent(date(2026, 12, 31), "Collecte des matières recyclables", None, KIND_RECYCLING),
        CityEvent(date(2027, 1, 14), "Séance ordinaire du conseil", f"{BASE}page/", KIND_COUNCIL),
    ]
    # Page de décembre qui montre déjà le début de janvier.
    december = parse_calendar(calendar_page(box("2", "Janvier", "Patin libre")), 2026, 12)
    assert december[0].day == date(2027, 1, 2)
    assert parse_calendar(calendar_page(), 2027, 1) == []
    with pytest.raises(ValueError, match="calendrier"):
        parse_calendar("<html></html>", 2027, 1)


def test_city_event_sector() -> None:
    event = CityEvent(date(2027, 1, 5), "x", None, KIND_GARBAGE, "est")
    assert event.applies_to("est")
    assert not event.applies_to("ouest")
    assert not event.applies_to(None)
    assert CityEvent(date(2027, 1, 5), "x", None, KIND_RECYCLING).applies_to(None)


def test_parse_french_date() -> None:
    assert parse_french_date("Mercredi, 2 decembre 2026") == date(2026, 12, 2)
    assert parse_french_date("1er janvier 2027") == date(2027, 1, 1)
    assert parse_french_date("sans date") is None
    assert parse_french_date("2 brumaire 2026") is None
    assert parse_french_date("31 février 2026") is None


NEWS_PAGE = (
    '<h3> <a href="nouvelles/offre-emploi/">Offre d&#39;emploi</a> </h3>'
    '<section class="newsdetails"><div><h3 class="text-sm active">Offre d&#39;emploi</h3>'
    '<span class="date-news active" style="display:block">Mercredi, 2 decembre 2026</span>'
    "<div>Premier paragraphe.</div><div><br></div><div>Deuxi&egrave;me.</div>"
    '<a class="facebook" href="#">Partager</a></div></section>'
)


def test_parse_news() -> None:
    item = parse_news(NEWS_PAGE, BASE)
    assert item.title == "Offre d'emploi"
    assert item.text == "Premier paragraphe.\n\nDeuxième."
    assert item.published == date(2026, 12, 2)
    assert item.url == f"{BASE}nouvelles/offre-emploi/"

    bare = parse_news('<section class="newsdetails"><h3>Titre</h3><p>Texte</p></section>', BASE)
    assert bare.published is None
    assert bare.url is None
    assert bare.text == "Texte"

    with pytest.raises(ValueError, match="nouvelle"):
        parse_news("<html></html>", BASE)
    with pytest.raises(ValueError, match="nouvelle"):
        parse_news('<section class="newsdetails">sans titre</section>', BASE)


HOME = (45.83, -73.42)
DEC_1 = 1796083200000  # 1er décembre 2026, 0 h UTC
POINTS = {
    "features": [
        {
            "attributes": {
                "globalid": "{AAA}",
                "type_de_travaux": "Travaux en urgence",
                "liste_des_travaux_durgence": "Bris d'aqueduc",
                "adresse": "790, montée Saint-Sulpice ",
                "entrave_la_circulation": "Oui",
                "fermeture_partielle": "Une_voie",
                "d_tour_de_la_circulation": "Par la rue X",
                "d_but_des_travaux": DEC_1,
                "fin_des_travaux": DEC_1 + 86_400_000,
                "informations_suppl_mentaires": "Merci de votre patience.",
                "personne_ressource": "Ne pas montrer",
                "CreationDate": DEC_1 + 3_600_000,
            },
            "geometry": {"x": -73.42, "y": 45.831},
        },
        {
            "attributes": {
                "globalid": "{BBB}",
                "type_de_travaux": "Ébullition préventive en vigueur",
                "adresses_vis_es": "1 à 99, rue A\n2 à 50, rue B",
                "CreationDate": DEC_1,
            },
            "geometry": {},
        },
        {
            "attributes": {
                "globalid": "{CCC}",
                "type_de_travaux": "Travaux planifiés",
                "liste_des_travaux_planifi_s": "Aménagement du réseau cyclable",
                "rue_1": "rue A",
                "rue_2": "rue B",
            },
        },
        {"attributes": {"globalid": None}},
        {
            "attributes": {
                "globalid": "{DDD}",
                "type_de_travaux": "Ébullition préventive terminée",
                "adresse_approximative": "Secteur du parc",
                "lev_e_davis_d_bullition": DEC_1,
                "CreationDate": DEC_1 - 3_600_000,
            },
        },
        {
            "attributes": {
                "globalid": "{EEE}",
                "type_de_travaux": "Organismes publics et privés",
                "liste_travaux_organismes_public": "Entretien du réseau de distribution",
            },
        },
        {"attributes": {"globalid": "{FFF}"}},
        "pas une fiche",
    ]
}
ZONES = {
    "features": [
        {
            "attributes": {"parentglobalid": "{BBB}"},
            "geometry": {
                "rings": [[[-73.5, 45.8], [-73.3, 45.8], [-73.3, 45.9], [-73.5, 45.9], [-73.5, 45.8]]]
            },
        },
        {"attributes": {}, "geometry": {}},
    ]
}


def test_parse_alerts() -> None:
    alerts = parse_alerts(POINTS, ZONES, HOME, TZ)
    by_uid = {alert.uid: alert for alert in alerts}
    assert [alert.uid for alert in alerts][:3] == ["{aaa}", "{bbb}", "{ddd}"]
    assert len(alerts) == 6

    urgent = by_uid["{aaa}"]
    assert urgent.title == "Bris d'aqueduc : 790, montée Saint-Sulpice"
    assert urgent.nature == "Bris d'aqueduc"
    assert 100 <= urgent.distance_m <= 120
    assert not urgent.in_zone
    assert urgent.is_near(500)
    assert not urgent.is_near(50)
    lines = urgent.text.splitlines()
    assert lines[0] == "Travaux en urgence"
    assert "Nature : Bris d'aqueduc" in lines
    assert "Lieu : 790, montée Saint-Sulpice" in lines
    assert "Début : 30 novembre 2026 à 19 h 00" in lines
    assert "Fin : 1er décembre 2026 à 19 h 00" in lines
    assert "Circulation : Oui (une voie)" in lines
    assert "Détour : Par la rue X" in lines
    assert lines[-1] == "Merci de votre patience."
    assert "Ne pas montrer" not in urgent.text
    assert urgent.is_active(datetime(2026, 12, 1, 12, tzinfo=UTC))
    assert not urgent.is_active(datetime(2026, 12, 3, tzinfo=UTC))
    data = urgent.as_dict(500)
    assert data["titre"] == urgent.title
    assert data["fin"] == "2026-12-02T00:00:00+00:00"
    assert data["pres_de_chez_moi"] is True

    boil = by_uid["{bbb}"]
    assert boil.is_boil_notice
    assert boil.in_zone
    assert boil.distance_m is None
    assert boil.title == "Avis d'ébullition préventive : 1 à 99, rue A"
    assert "Adresses visées : 1 à 99, rue A\n2 à 50, rue B" in boil.text
    assert boil.as_dict(0)["debut"] is None

    assert by_uid["{ccc}"].title == "Aménagement du réseau cyclable et piétonnier : rue A et rue B"
    finished = by_uid["{ddd}"]
    assert finished.title == "Fin de l'avis d'ébullition : Secteur du parc"
    assert "Levée de l'avis : 30 novembre 2026 à 19 h 00" in finished.text
    assert not finished.is_active(datetime(2026, 11, 1, tzinfo=UTC))
    assert by_uid["{eee}"].title == "Entretien du réseau électrique (Hydro-Québec)"
    assert by_uid["{fff}"].title == "Travaux en urgence"

    far = parse_alerts(POINTS, ZONES, None, TZ)
    assert all(alert.distance_m is None and not alert.in_zone for alert in far)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "inattendue"),
        ({"error": {"code": 400, "message": "Invalid query"}}, "Invalid query"),
        ({"error": "panne"}, "panne"),
        ({"features": None}, "sans fiches"),
    ],
)
def test_arcgis_errors(data: object, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_alerts(data, {"features": []}, HOME, TZ)
    with pytest.raises(ValueError, match=message):
        sector_found(data)


def test_geometry() -> None:
    assert sector_found({"features": [{"attributes": {"OBJECTID": 1}}]})
    assert not sector_found({"features": []})
    assert round(distance_m(45.83, -73.42, 45.84, -73.42)) == 1112
    square = [[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0], [0.0, 0.0]]]
    assert point_in_rings(0.5, 0.5, square)
    assert not point_in_rings(1.5, 0.5, square)


def test_parse_rinks() -> None:
    layers = {
        2: {
            "features": [
                {"attributes": {"OBJECTID": 4, "Parc": "Parc du Partage", "Condition": "Ouverte, passable"}},
                {"attributes": {"OBJECTID": 5, "Parc": "Parc du Partage", "Condition": "Inconnue"}},
                {"attributes": {"OBJECTID": 6, "Parc": "Parc X", "Condition": None, "Adresse": ""}},
                {"attributes": {"Parc": "Sans numéro"}},
            ]
        },
        1: {
            "features": [
                {
                    "attributes": {
                        "OBJECTID": 1,
                        "Parc": "Parc des Moissons",
                        "Condition": "Ouverte",
                        "Etat": "Bonne",
                        "Adresse": " 1, rue A ",
                        "Nbglace": 1,
                        "Horaire_patin": "10 h à 21 h",
                        "Horaire_hockey": "18 h à 21 h",
                        "Commentaires": "Grande patinoire - entretenue",
                    }
                },
                {
                    "attributes": {
                        "OBJECTID": 2,
                        "Parc": "Parc des Moissons",
                        "Condition": "Fermée",
                        "Commentaires": "Petite patinoire",
                    }
                },
                {"attributes": {"OBJECTID": 3, "Parc": ""}},
            ]
        },
        3: {"features": []},
    }
    rinks = parse_rinks(layers)
    assert [(rink.key, rink.name, rink.condition) for rink in rinks] == [
        ("1_1", "Parc des Moissons (grande patinoire)", RINK_OPEN),
        ("1_2", "Parc des Moissons (petite patinoire)", RINK_CLOSED),
        ("2_4", "Parc du Partage 1", RINK_PASSABLE),
        ("2_5", "Parc du Partage 2", None),
        ("2_6", "Parc X", None),
    ]
    big = rinks[0]
    assert big.ice == "Bonne"
    assert big.address == "1, rue A"
    assert big.sheets == "1"
    assert big.skating_hours == "10 h à 21 h"
    assert big.hockey_hours == "18 h à 21 h"
    assert rinks[4].address is None
    with pytest.raises(ValueError, match="sans fiches"):
        parse_rinks({1: {}})


TAXES_PAGE = (
    "<h2>Envoi du compte de taxes municipales</h2><p>Les dates d&rsquo;&eacute;ch&eacute;ance pour "
    "l&rsquo;ann&eacute;e 2026 sont les suivantes :</p><ul>"
    '<li><span style="text-decoration: line-through;">1<sup>er</sup> versement : '
    "le mercredi 25 f&eacute;vrier 2026</span></li>"
    "<li>2<sup>e</sup> versement : le mercredi 22 avril 2026</li>"
    "<li>3<sup>e</sup> versement : le mercredi 31 juin 2026</li></ul>"
    '<span style="font-weight: bold;">Mise à la poste des comptes de taxes : 22 janvier 2026</span><br>'
)


def test_parse_taxes() -> None:
    events = parse_taxes(TAXES_PAGE, "page")
    assert [(event.day, event.title, event.kind) for event in events] == [
        (date(2026, 1, 22), "Taxes municipales : envoi des comptes", KIND_TAX_MAILING),
        (date(2026, 2, 25), "Taxes municipales : 1er versement", KIND_TAX_PAYMENT),
        (date(2026, 4, 22), "Taxes municipales : 2e versement", KIND_TAX_PAYMENT),
    ]
    assert events[0].url == "page"


def test_parse_taxes_without_payment() -> None:
    with pytest.raises(ValueError, match="versement"):
        parse_taxes("<p>Mise à la poste des comptes de taxes : 31 janvier 2026</p>", None)


def test_dog_licence_events() -> None:
    events = dog_licence_events(2027, "page")
    assert [(event.day, event.kind) for event in events] == [
        (date(2027, 1, 1), KIND_DOG_LICENCE),
        (date(2027, 2, 28), KIND_DOG_LICENCE),
    ]
    assert dog_licence_events(2028, None)[1].day == date(2028, 2, 29)


@pytest.mark.parametrize(
    ("title", "kind"),
    [
        ("Vente-débarras gratuite", KIND_GARAGE_SALE),
        ("Collecte de sapins naturels par le Club entrepreneur du Cégep - 15 $", KIND_TREES),
        ("Journée de l'environnement | Distribution de compost et de paillis", KIND_COMPOST),
        ("Rappel - 1er versement du compte de taxes municipales", KIND_TAX_REMINDER),
        ("Collecte des matières organiques (compost)", None),
        ("Illumination du sapin de Noël", None),
        ("Marché de Noël", None),
    ],
)
def test_title_kind(title: str, kind: str | None) -> None:
    assert title_kind(title) == kind


def test_calendar_seasonal_titles_stay_activities() -> None:
    """Classées comme activités : elles restent dans le calendrier des activités."""
    page = calendar_page(
        box("23", "Mai", "Vente-débarras gratuite"),
        box("10", "Janvier", "Collecte de sapins naturels par le Club entrepreneur du Cégep - 15 $"),
    )
    assert [event.kind for event in parse_calendar(page, 2026, 5)] == [KIND_ACTIVITY, KIND_ACTIVITY]


def test_tax_reminders_and_merge() -> None:
    calendar = [
        CityEvent(
            date(2026, 2, 25), "Rappel - 1er versement du compte de taxes municipales", "c1", KIND_ACTIVITY
        ),
        CityEvent(
            date(2026, 10, 28), "Rappel - 4e versement du compte de taxes municipales", "c4", KIND_ACTIVITY
        ),
        CityEvent(date(2026, 3, 1), "Marché", None, KIND_ACTIVITY),
    ]
    reminders = tax_reminders(calendar)
    assert [(event.day, event.title, event.kind) for event in reminders] == [
        (date(2026, 2, 25), "Taxes municipales : 1er versement", KIND_TAX_PAYMENT),
        (date(2026, 10, 28), "Taxes municipales : 4e versement", KIND_TAX_PAYMENT),
    ]
    merged = merge_tax_events(parse_taxes(TAXES_PAGE, "page"), reminders)
    # Le 1er versement de la page n'est pas doublé; le 4e vient du calendrier.
    assert [(event.day, event.url) for event in merged] == [
        (date(2026, 1, 22), "page"),
        (date(2026, 2, 25), "page"),
        (date(2026, 4, 22), "page"),
        (date(2026, 10, 28), "c4"),
    ]
    assert merge_tax_events([], reminders) == reminders


def test_parse_school_taxes() -> None:
    page = (FIXTURES / "taxe_scolaire.html").read_text(encoding="utf-8")
    events = parse_school_taxes(page, "page")
    assert [(event.day, event.title, event.kind) for event in events] == [
        (date(2026, 8, 10), "Taxe scolaire : envoi du compte", KIND_SCHOOL_TAX_MAILING),
        (date(2026, 9, 10), "Taxe scolaire : 1er versement", KIND_SCHOOL_TAX_PAYMENT),
        (date(2026, 12, 9), "Taxe scolaire : 2e versement", KIND_SCHOOL_TAX_PAYMENT),
    ]
    with pytest.raises(ValueError, match="taxe scolaire"):
        parse_school_taxes("<p>Pour l'année 2027-2028 : à venir</p>", None)


def test_parse_public_notices() -> None:
    page = (FIXTURES / "avis_publics.html").read_text(encoding="utf-8")
    notices = parse_public_notices(page)
    assert [(notice.day, notice.title) for notice in notices] == [
        (date(2026, 12, 9), "Assemblée publique de consultation : Règlement 300-82-2026"),
        (date(2026, 11, 18), "Dérogations mineures - décembre 2026"),
        (date(2026, 11, 16), "Promulgation - règlement 342-2026"),
    ]
    assert notices[0].url.endswith("assemblee-publique-consultation-300-82-2026.pdf")
    assert notices[0].as_dict()["date"] == "2026-12-09"
    with pytest.raises(ValueError, match="avis publics"):
        parse_public_notices("<html>Erreur</html>")


def test_snow_priority_prefers_the_street_of_the_address() -> None:
    square = [
        [[-73.0001, 45.0], [-72.9999, 45.0], [-72.9999, 45.0001], [-73.0001, 45.0001], [-73.0001, 45.0]]
    ]
    assert polygon_distance_m(45.00005, -73.0, square) == 0
    # Environ 11 m au sud du carré.
    assert 10 < polygon_distance_m(44.9999, -73.0, square) < 12

    far = [[[x + 0.0003, y] for x, y in ring] for ring in square]
    data = {
        "features": [
            {"attributes": {"Nom": "RUE DU COIN", "Priorite": "3"}, "geometry": {"rings": square}},
            {"attributes": {"Nom": "RUE SAINT-JEAN OUEST", "Priorite": "2"}, "geometry": {"rings": far}},
            {"attributes": {"Nom": None}, "geometry": {"rings": square}},
        ]
    }
    home = (44.9999, -73.0)
    nearest = parse_snow_priority(data, home, None)
    assert nearest is not None
    assert (nearest.street, nearest.priority) == ("RUE DU COIN", 3)
    mine = parse_snow_priority(data, home, "SAINT-JEAN OUEST")
    assert mine is not None
    assert (mine.street, mine.priority) == ("RUE SAINT-JEAN OUEST", 2)
    # Une autre rue que celles des environs : la plus proche.
    assert parse_snow_priority(data, home, "NOTRE-DAME").street == "RUE DU COIN"  # type: ignore[union-attr]
    assert parse_snow_priority({"features": []}, home, None) is None


def test_flood_zone_matches_civic_number_and_street() -> None:
    data = json.loads((FIXTURES / "zone_inondable.json").read_text(encoding="utf-8"))
    found = parse_flood_zone(data, 130, "PARC")
    assert found.in_zone
    assert found.risk == "Faible"
    assert found.address == "130 avenue du PARC"
    assert not parse_flood_zone(data, 1130, "PARC").in_zone
    assert not parse_flood_zone(data, 130, "SAINT-ETIENNE").in_zone
    assert not parse_flood_zone(data, None, "PARC").in_zone
    assert found.match == "adresse"


def test_flood_zone_nearby() -> None:
    data = json.loads((FIXTURES / "zone_inondable_parc.json").read_text(encoding="utf-8"))
    home = (45.820606, -73.456766)
    found = parse_flood_nearby(data, home, 30)
    assert found is not None
    assert (found.address, found.match, found.risk) == ("412 rue des ORMES", "proximite", "Faible")
    assert parse_flood_nearby(data, home, 5) is None
    assert parse_flood_nearby({"features": []}, home, 30) is None


def test_district_and_assessment() -> None:
    district = parse_district(json.loads((FIXTURES / "district.json").read_text(encoding="utf-8")))
    assert district is not None
    assert (district.number, district.name) == (3, "Joseph-Édouard-Faribault")
    assessment = parse_assessment(json.loads((FIXTURES / "role_evaluation.json").read_text(encoding="utf-8")))
    assert assessment is not None
    assert (assessment.civic, assessment.street) == (2501, "PRESQU'ILE")
    assert (assessment.land, assessment.building, assessment.total) == (252000, 686900, 938900)
    assert assessment.previous_total == 766500
    assert assessment.variation_pc == 22.5
    assert parse_district({"features": []}) is None
    assert parse_assessment({"features": []}) is None


def test_council_videos_keep_only_council_meetings() -> None:
    videos = parse_council_videos((FIXTURES / "council_videos.xml").read_text(encoding="utf-8"))
    assert len(videos) == 3
    assert all("conseil" in video.title.lower() for video in videos)
    with pytest.raises(ValueError, match="vidéos"):
        parse_council_videos("<html></html>")
