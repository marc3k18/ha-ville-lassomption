"""Constantes de l'intégration Ville de L'Assomption."""

from datetime import timedelta

DOMAIN = "ville_lassomption"
NAME = "Ville de L'Assomption"

BASE_URL = "https://www.ville.lassomption.qc.ca/"
POPUP_URL = f"{BASE_URL}ajax_asset/frontend_controller.php"
PARKING_PAGE_URL = f"{BASE_URL}stationnement-hivernal-vla/"
CALENDAR_URL = BASE_URL + "calendrier/{month:02d}-{year}/"
NEWS_URL = f"{BASE_URL}nouvelles/"
TAXES_URL = f"{BASE_URL}paiement-taxes/"
DOG_LICENCE_URL = f"{BASE_URL}licence-chiens/"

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

UPDATE_INTERVAL = timedelta(minutes=15)
CALENDAR_INTERVAL = timedelta(hours=12)
ALERTS_INTERVAL = timedelta(minutes=15)
NEWS_INTERVAL = timedelta(hours=1)
RINKS_INTERVAL = timedelta(minutes=30)
TAXES_INTERVAL = timedelta(hours=12)
BEACH_INTERVAL = timedelta(hours=1)
REQUEST_TIMEOUT = 20

# Le calendrier est lu du mois passé jusqu'au premier mois vide, sans dépasser cette limite.
CALENDAR_MAX_MONTHS = 26

# Options.
CONF_SECTOR = "secteur"
CONF_RADIUS = "rayon"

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

# Résultat de la dernière lecture du site (capteur de diagnostic).
RESULT_OK = "ok"
RESULT_NO_NOTICE = "aucun_avis"
RESULT_UNREACHABLE = "injoignable"
RESULT_HTTP_ERROR = "erreur_http"
RESULT_BAD_ANSWER = "reponse_illisible"
RESULTS = [RESULT_OK, RESULT_NO_NOTICE, RESULT_UNREACHABLE, RESULT_HTTP_ERROR, RESULT_BAD_ANSWER]

# Taille maximale de la réponse brute gardée pour les diagnostics.
RAW_MAX_LENGTH = 5000

ISSUE_BAD_ANSWER = "reponse_illisible"
ISSUE_NO_SECTOR = "secteur_inconnu"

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
DEVICE_COLLECTION = "collecte_{kind}"
