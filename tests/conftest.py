"""Fixtures communes."""

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ville_lassomption.api import Reading
from custom_components.ville_lassomption.const import DOMAIN, NAME, RESULT_OK
from custom_components.ville_lassomption.parser import parse_response

# Vraie réponse du site de la Ville le 6 décembre 2026.
ALLOWED_BODY = chr(0xFEFF) + (
    '{"id":"36","lang":"fr","titre":"Stationnement hivernal - PERMIS",'
    '"texte":"<span style=\\"font-weight: bold;\\">STATIONNEMENT DE NUIT <br>DU 6 AU 7<\\/span>'
    '<span style=\\"font-weight: bold;\\">&nbsp;D&Eacute;CEMBRE<\\/span><div><div>'
    '<span style=\\"font-weight: bold;\\">PERMIS DE MINUIT \\u00c0 6 H<\\/span> <\\/div> <\\/div>",'
    '"image":"stationnement-hivernal-permis.png","color":"#618d3d","lien":""}'
)
ALLOWED_NOTICE = parse_response(ALLOWED_BODY)
ALLOWED_READING = Reading(RESULT_OK, ALLOWED_NOTICE, 200, 120, None, ALLOWED_BODY)

CLIENT = "custom_components.ville_lassomption.VilleLAssomptionClient.async_read"
FLOW_CLIENT = "custom_components.ville_lassomption.config_flow.VilleLAssomptionClient.async_get_notice"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Active l'intégration maison dans chaque test."""


@pytest.fixture
def mock_entry() -> MockConfigEntry:
    """Une entrée de configuration."""
    return MockConfigEntry(domain=DOMAIN, title=NAME, data={}, unique_id=DOMAIN)


@pytest.fixture
def mock_read() -> Generator[AsyncMock]:
    """Remplace la lecture du site faite par l'intégration."""
    with patch(CLIENT, AsyncMock(return_value=ALLOWED_READING)) as mock:
        yield mock
