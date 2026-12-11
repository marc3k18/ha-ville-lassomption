"""Constantes de l'intégration Ville de L'Assomption."""

from datetime import timedelta

DOMAIN = "ville_lassomption"
NAME = "Ville de L'Assomption"

BASE_URL = "https://www.ville.lassomption.qc.ca/"
POPUP_URL = f"{BASE_URL}ajax_asset/frontend_controller.php"
PARKING_PAGE_URL = f"{BASE_URL}stationnement-hivernal-vla/"
CALENDAR_URL = BASE_URL + "calendrier/{month:02d}-{year}/"
LIBRARY_CALENDAR_URL = BASE_URL + "calendrier-des-activites-bibliotheque/{month:02d}-{year}/"
WATERING_URL = f"{BASE_URL}arrosage-des-pelouses/"
WATER_METER_URL = f"{BASE_URL}compteur-eau/"
WATER_METER_FORM_URL = "https://services.ville.lassomption.qc.ca/compteurs/entree_lecture"
# Écoparc de la MRC de L'Assomption.
ECOPARC_URL = (
    "https://www.mrclassomption.qc.ca/services/amenagement-du-territoire/environnement/"
    "gestion-des-matieres-residuelles/ecoparcs/coordonnees-et-horaires"
)
NEWS_URL = f"{BASE_URL}nouvelles/"
TAXES_URL = f"{BASE_URL}paiement-taxes/"
DOG_LICENCE_URL = f"{BASE_URL}licence-chiens/"
PUBLIC_NOTICES_URL = f"{BASE_URL}avis-publics/"
# Taxe scolaire : Centre de services scolaire des Affluents (pas la Ville).
SCHOOL_TAX_URL = "https://cssda.gouv.qc.ca/citoyens/taxe-scolaire/"

# Données publiques de la Ville sur ArcGIS (cartes Info-Travaux, secteurs de collecte, patinoires).
ARCGIS_URL = "https://services9.arcgis.com/hcaJWZHFtN5aFHXa/arcgis/rest/services/"
ALERTS_URL = f"{ARCGIS_URL}survey123_35de01d903b74a05a2e2396b74f2cb14_results/FeatureServer/0/query"
ALERT_ZONES_URL = f"{ARCGIS_URL}survey123_35de01d903b74a05a2e2396b74f2cb14_results/FeatureServer/1/query"
SECTORS_URL = f"{ARCGIS_URL}Carte_web_Secteurs_de_collecte_des_ordures_3_WFL1/FeatureServer/{{layer}}/query"
RINKS_URL = f"{ARCGIS_URL}LOI_PatinoiresMAJ/FeatureServer/{{layer}}/query"
RINK_LAYERS = (1, 2, 3)
INFO_TRAVAUX_URL = "https://bit.ly/Info-travauxVLA"
# Récit ArcGIS « Loisirs estivaux » de la Ville : l'état de la plage du parc Léo-Jacques y est écrit.
BEACH_STORY_ID = "ffab69c8431b4e52b3ae0cfc365a66c0"
BEACH_DATA_URL = f"https://www.arcgis.com/sharing/rest/content/items/{BEACH_STORY_ID}/data"
BEACH_PAGE_URL = f"https://storymaps.arcgis.com/stories/{BEACH_STORY_ID}"
# Patinoire de l'étang du parc écologique (carte « Loisirs hivernaux »).
POND_RINK_URL = f"{ARCGIS_URL}VLA_LoisirsHiver/FeatureServer/1/query"
# Stationnements permis la nuit l'hiver (carte « Stationnement alternatif hivernal »).
WINTER_LOTS_URL = f"{ARCGIS_URL}StationnementsHiver/FeatureServer/0/query"
WINTER_LOTS_MAP_URL = (
    "https://lassomption.maps.arcgis.com/apps/instant/basic/index.html?appid=2fdbf9ca7c794e378a5cdcc64975b601"
)
# Ma propriété : priorité de déneigement, district électoral, zone inondable et rôle d'évaluation.
SNOW_PRIORITY_URL = f"{ARCGIS_URL}Priorités_déneigement_2026_2/FeatureServer/2/query"
SNOW_PRIORITY_MAP_URL = "https://experience.arcgis.com/experience/defc868e97ef4ef79d16c17f8a67b719"
DISTRICTS_URL = f"{ARCGIS_URL}Districts2020/FeatureServer/0/query"
DISTRICTS_PAGE_URL = f"{BASE_URL}carte-districts/"
FLOOD_URL = f"{ARCGIS_URL}INC_ProprietesZoneInondable_WFL1/FeatureServer/0/query"
FLOOD_MAP_URL = "https://storymaps.arcgis.com/stories/dfe18bde4e29466ba9815874605cb870"
ASSESSMENT_URL = f"{ARCGIS_URL}TRE_VariationsRoleUE_2025_v3/FeatureServer/1/query"
ASSESSMENT_MAP_URL = "https://lassomption.maps.arcgis.com/apps/instant/sidebar/index.html?appid=017f47f005624045b11f345a925233a0"
# Rues cherchées autour de la maison pour la priorité de déneigement (mètres).
SNOW_PRIORITY_RADIUS = 150
# Une maison absente de la liste par son adresse : la plus proche de la liste, à 30 m au plus.
FLOOD_RADIUS = 30
# Séances du conseil : ordres du jour (page de la Ville) et vidéos (chaîne YouTube de la Ville).
COUNCIL_PAGE_URL = f"{BASE_URL}seances-conseil/"
COUNCIL_VIDEOS_URL = "https://www.youtube.com/feeds/videos.xml?channel_id=UCTq9pUFk55QBC-NPdnpPdxQ"

UPDATE_INTERVAL = timedelta(minutes=15)
CALENDAR_INTERVAL = timedelta(hours=12)
ALERTS_INTERVAL = timedelta(minutes=15)
NEWS_INTERVAL = timedelta(hours=1)
RINKS_INTERVAL = timedelta(minutes=30)
TAXES_INTERVAL = timedelta(hours=12)
BEACH_INTERVAL = timedelta(hours=1)
CATEGORIES_INTERVAL = timedelta(hours=12)
ECOPARC_INTERVAL = timedelta(hours=24)
PUBLIC_NOTICES_INTERVAL = timedelta(hours=3)
SCHOOL_TAX_INTERVAL = timedelta(hours=24)
WINTER_LOTS_INTERVAL = timedelta(hours=24)
PROPERTY_INTERVAL = timedelta(days=7)
COUNCIL_INTERVAL = timedelta(hours=6)
REQUEST_TIMEOUT = 20

# Le calendrier est lu du mois passé jusqu'au premier mois vide, sans dépasser cette limite.
CALENDAR_MAX_MONTHS = 26
# Les calendriers par catégorie : le mois en cours et les deux suivants.
CATEGORY_MONTHS = 3

# Catégories des calendriers du site (filtre « categorie[] »). Les collectes ont leur propre lecture.
CITY_CATEGORIES = {"sport_loisirs": 6, "culturel": 14, "cour_municipale": 16, "autres": 17}
LIBRARY_CATEGORIES = {
    "biblio_ados": 8,
    "biblio_adultes": 9,
    "biblio_jeunes": 10,
    "biblio_bibliotheque": 7,
    "biblio_expositions": 18,
}

# Options.
CONF_SECTOR = "secteur"
CONF_RADIUS = "rayon"
CONF_CIVIC_PARITY = "numero_civique"
PARITY_EVEN = "pair"
PARITY_ODD = "impair"
PARITIES = [PARITY_EVEN, PARITY_ODD]
SYSTEM_HOSE = "boyau"
SYSTEM_SPRINKLER = "gicleurs"
WATERING_SYSTEMS = [SYSTEM_HOSE, SYSTEM_SPRINKLER]

# Groupes qu'on active ou désactive dans les options. Un groupe désactivé n'a aucune entité
# et sa source n'est pas lue.
CONF_PARKING = "stationnement"
CONF_COLLECTIONS = "collectes"
CONF_ALERTS = "alertes"
CONF_CITY_CALENDARS = "conseil_activites"
CONF_NEWS = "nouvelles"
CONF_RINKS = "patinoires"
CONF_TAXES = "taxes"
CONF_DOG_LICENCE = "licence_chien"
CONF_BEACH = "plage"
CONF_LIBRARY = "bibliotheque"
CONF_WATERING = "arrosage"
CONF_ECOPARC = "ecoparc"
CONF_WATER_METER = "compteur_eau"
CONF_SEASONAL = "evenements_saisonniers"
CONF_PUBLIC_NOTICES = "avis_publics"
CONF_SCHOOL_TAX = "taxe_scolaire"
CONF_PROPERTY = "ma_propriete"
# Le numéro civique de la maison, quand le lot au rôle en a un autre (parc, condos, terrain partagé).
CONF_MY_CIVIC = "mon_numero_civique"
GROUP_DEFAULTS = {
    CONF_PARKING: True,
    CONF_COLLECTIONS: True,
    CONF_ALERTS: True,
    CONF_CITY_CALENDARS: True,
    CONF_NEWS: True,
    CONF_RINKS: False,
    CONF_TAXES: True,
    CONF_DOG_LICENCE: False,
    CONF_BEACH: False,
    CONF_LIBRARY: False,
    CONF_WATERING: False,
    CONF_ECOPARC: False,
    CONF_WATER_METER: False,
    CONF_SEASONAL: True,
    CONF_PUBLIC_NOTICES: True,
    CONF_SCHOOL_TAX: False,
    CONF_PROPERTY: False,
}
SECTOR_EAST = "est"
SECTOR_WEST = "ouest"
SECTORS = [SECTOR_EAST, SECTOR_WEST]
SECTOR_LAYERS = {SECTOR_EAST: 1, SECTOR_WEST: 2}
DEFAULT_RADIUS = 500

# Sources lues, pour le diagnostic.
SOURCE_PARKING = "stationnement"
SOURCE_CALENDAR = "calendrier"
SOURCE_ALERTS = "alertes"
SOURCE_NEWS = "nouvelles"
SOURCE_RINKS = "patinoires"
SOURCE_TAXES = "taxes"
SOURCE_BEACH = "plage"
SOURCE_CATEGORIES = "categories"
SOURCE_ECOPARC = "ecoparc"
SOURCE_PUBLIC_NOTICES = "avis_publics"
SOURCE_SCHOOL_TAX = "taxe_scolaire"
SOURCE_WINTER_LOTS = "stationnements_hiver"
SOURCE_PROPERTY = "propriete"
SOURCE_COUNCIL = "seances_conseil"

# Résultat de la dernière lecture du site (capteur de diagnostic).
RESULT_OK = "ok"
RESULT_NO_NOTICE = "aucun_avis"
RESULT_UNREACHABLE = "injoignable"
RESULT_HTTP_ERROR = "erreur_http"
RESULT_BAD_ANSWER = "reponse_illisible"
RESULT_CACHE = "cache"
RESULTS = [
    RESULT_OK,
    RESULT_NO_NOTICE,
    RESULT_UNREACHABLE,
    RESULT_HTTP_ERROR,
    RESULT_BAD_ANSWER,
    RESULT_CACHE,
]

# Copie locale : délai d'écriture regroupée, âge maximal d'un avis de stationnement repris
# de la copie, et âge à partir duquel une réparation signale une copie trop vieille.
CACHE_SAVE_DELAY = 30
CACHE_NOTICE_MAX_AGE = timedelta(hours=12)
CACHE_STALE_AFTER = timedelta(days=2)

# Taille maximale de la réponse brute gardée pour les diagnostics.
RAW_MAX_LENGTH = 5000

ISSUE_BAD_ANSWER = "reponse_illisible"
ISSUE_NO_SECTOR = "secteur_inconnu"
ISSUE_STALE_CACHE = "cache_ancien"

EVENT_NEW_ALERT = "nouvelle_alerte"

# Appareils : un par groupe, reliés à l'appareil technique Ville de L'Assomption.
DEVICE_PARKING = "stationnement"
DEVICE_ALERTS = "alertes"
DEVICE_CITY_CALENDARS = "conseil_activites"
DEVICE_NEWS = "nouvelles"
DEVICE_RINKS = "patinoires"
DEVICE_TAXES = "taxes"
DEVICE_DOG_LICENCE = "licence_chien"
DEVICE_BEACH = "plage"
DEVICE_LIBRARY = "bibliotheque"
# Un appareil par système d'arrosage (boyau, gicleurs).
DEVICE_WATERING = "arrosage_{system}"
DEVICE_ECOPARC = "ecoparc"
DEVICE_WATER_METER = "compteur_eau"
DEVICE_COLLECTION = "collecte_{kind}"
DEVICE_SEASONAL = "evenements_saisonniers"
DEVICE_PUBLIC_NOTICES = "avis_publics"
DEVICE_SCHOOL_TAX = "taxe_scolaire"
DEVICE_PROPERTY = "ma_propriete"

# Nombre d'avis publics gardés dans l'attribut de la liste.
MAX_LISTED_NOTICES = 10
