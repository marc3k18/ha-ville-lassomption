"""Constantes de l'intégration Ville de L'Assomption."""

from datetime import timedelta

DOMAIN = "ville_lassomption"
NAME = "Ville de L'Assomption"

BASE_URL = "https://www.ville.lassomption.qc.ca/"
POPUP_URL = f"{BASE_URL}ajax_asset/frontend_controller.php"
PARKING_PAGE_URL = f"{BASE_URL}stationnement-hivernal-vla/"

UPDATE_INTERVAL = timedelta(minutes=15)
REQUEST_TIMEOUT = 20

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
