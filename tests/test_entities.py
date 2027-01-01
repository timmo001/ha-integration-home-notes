"""Test the entities."""

from homeassistant.components.notify import DOMAIN as NOTIFY_DOMAIN
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import Context, HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockUser

from .conftest import Call


@pytest.mark.usefixtures("init_integration")
async def test_entities(
    hass: HomeAssistant, call: Call, get_note: Call, hass_admin_user: MockUser
) -> None:
    """Test that the entities follow the board, without a note's text."""

    def states() -> tuple[str, str]:
        sensor = hass.states.get("sensor.home_notes_open_notes")
        problem = hass.states.get("binary_sensor.home_notes_needs_attention")
        return sensor.state, problem.state

    assert states() == ("0", "off")
    note_id = (
        await call("add_note", title="Leak", message="Secret", level="error", tag="a")
    )["note_id"]
    assert states() == ("1", "on")
    attributes = dict(hass.states.get("event.home_notes_note").attributes)
    assert attributes.pop("event_types") == [
        "added",
        "updated",
        "known",
        "done",
        "reopened",
        "removed",
        "expired",
    ]
    assert attributes == {
        "event_type": "added",
        "note_id": note_id,
        "tag": "a",
        "type": "alert",
        "level": "error",
        "category": None,
        "title": "Leak",
        "source": None,
        "friendly_name": "Home notes Note",
    }
    await call("update_note", tag="a", status="known")
    assert states() == ("0", "off")
    assert hass.states.get("event.home_notes_note").attributes["event_type"] == "known"
    await call("remove_note", tag="a")

    await hass.services.async_call(
        NOTIFY_DOMAIN,
        "send_message",
        {"entity_id": "notify.home_notes", "message": "Dinner's at seven."},
        blocking=True,
        context=Context(user_id=hass_admin_user.id),
    )
    note = await get_note()
    assert (note["type"], note["message"]) == ("message", "Dinner's at seven.")
    assert note["sender"]["user_id"] == hass_admin_user.id
    assert note["expires_at"] is not None
    assert not any(
        "Dinner" in str(state.as_dict()) or "Secret" in str(state.as_dict())
        for state in hass.states.async_all()
    )


async def test_unavailable(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Test that the entities are unavailable while there's no board."""

    def unavailable() -> list[bool]:
        return [state.state == STATE_UNAVAILABLE for state in hass.states.async_all()]

    assert unavailable() == [False] * 4
    await hass.config_entries.async_unload(init_integration.entry_id)
    assert unavailable() == [True] * 4
    await hass.config_entries.async_setup(init_integration.entry_id)
    assert unavailable() == [False] * 4
