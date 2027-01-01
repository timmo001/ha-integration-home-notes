"""Test that Home Assistant still takes the blueprints."""

from pathlib import Path
import shutil

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest

BLUEPRINTS = Path(__file__).parent.parent / "blueprints" / "automation"


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str) -> str:
    """Start with the blueprints."""
    shutil.copytree(BLUEPRINTS, Path(hass_tmp_config_dir, "blueprints", "automation"))
    return hass_tmp_config_dir


@pytest.mark.usefixtures("init_integration")
async def test_blueprints(hass: HomeAssistant) -> None:
    """Test that an automation made from each blueprint runs."""
    needed = {"note_while_true": {"watched": "binary_sensor.door", "title": "Open"}}
    names = sorted(path.stem for path in BLUEPRINTS.glob("*.yaml"))
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": [
                {
                    "alias": name,
                    "use_blueprint": {
                        "path": f"{name}.yaml",
                        "input": needed.get(name, {}),
                    },
                }
                for name in names
            ]
        },
    )
    states = {name: hass.states.get(f"automation.{name}").state for name in names}
    assert states == dict.fromkeys(names, "on")
    assert len(names) == 3
