"""Le plan d'automatisation du rappel de versement est valide pour Home Assistant."""

from pathlib import Path

from homeassistant.components.automation.config import AUTOMATION_BLUEPRINT_SCHEMA
from homeassistant.components.blueprint.models import Blueprint
from homeassistant.util.yaml import load_yaml_dict

BLUEPRINT = (
    Path(__file__).parent.parent / "blueprints" / "automation" / "ville_lassomption" / "rappel_versement.yaml"
)


def test_blueprint_is_valid() -> None:
    blueprint = Blueprint(
        load_yaml_dict(str(BLUEPRINT)), expected_domain="automation", schema=AUTOMATION_BLUEPRINT_SCHEMA
    )
    assert set(blueprint.inputs) == {"capteur", "jours", "heure", "actions"}
    assert blueprint.metadata["source_url"].endswith("rappel_versement.yaml")
