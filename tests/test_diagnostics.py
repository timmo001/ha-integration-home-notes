"""Test the diagnostics."""

from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.home_notes.const import CONF_MAX_NOTES

from .conftest import Call


@pytest.mark.parametrize("options", [{CONF_MAX_NOTES: 50}])
async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    init_integration: MockConfigEntry,
    options: dict[str, Any],
    call: Call,
) -> None:
    """Test that there are counts and settings, and nothing of a note."""
    assert await async_setup_component(hass, "diagnostics", {})
    await call("add_note", title="Secret", tag="secret", source="Secret")
    await call("add_note", message="Secret", type="message", category="secret")
    await call("add_note", title="Secret", level="error", status="known")

    assert await get_diagnostics_for_config_entry(
        hass, hass_client, init_integration
    ) == {
        "options": {
            "max_notes": 50,
            "done_hours": 12,
            "message_days": 1,
            "untouched_days": 30,
            "restrict_changes": False,
        },
        "notes": {
            "total": 3,
            "type": {"alert": 2, "message": 1},
            "level": {"info": 2, "error": 1},
            "status": {"open": 2, "known": 1},
            "without_end": 2,
        },
    }
