"""Test the subscription."""

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.home_notes.const import DOMAIN

from .conftest import Call


async def test_subscription(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    hass_read_only_access_token: str,
    init_integration: MockConfigEntry,
    call: Call,
) -> None:
    """Test that an open card follows the board, through a reload too."""
    note_id = (await call("add_note", title="Front door is open"))["note_id"]
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": "home_notes/subscribe"})
    assert (await client.receive_json())["success"]

    async def event() -> dict:
        data = (await client.receive_json())["event"]
        assert data.pop("version") == 1
        return data

    board = await event()
    (note,) = board.pop("notes")
    assert board == {
        "event": "board",
        "ready": True,
        "configured": True,
        "restricted": False,
    }
    assert note.pop("created") == note.pop("updated")
    assert note == {
        "note_id": note_id,
        "type": "alert",
        "level": "info",
        "status": "open",
        "title": "Front door is open",
        "message": None,
        "tag": None,
        "category": None,
        "sender": None,
        "source": None,
        "done_at": None,
        "expires_at": None,
        "link": None,
        "link_label": None,
        "progress": None,
        "progress_max": None,
        "ends_at": None,
        "icon": None,
        "color": None,
        "look": None,
    }

    await call("update_note", note_id=note_id, level="warning")
    changed = await event()
    assert changed["event"] == "changed"
    assert [changed["level"] for changed in changed["notes"]] == ["warning"]

    await hass.config_entries.async_reload(init_integration.entry_id)
    assert await event() == {
        "event": "board",
        "ready": False,
        "configured": True,
        "restricted": False,
        "notes": [],
    }
    board = await event()
    assert board["ready"]
    assert board["notes"] == changed["notes"]

    await call("remove_note", note_id=note_id)
    assert await event() == {"event": "removed", "note_ids": [note_id]}

    await client.send_json_auto_id({"type": "unsubscribe_events", "subscription": 1})
    assert (await client.receive_json())["success"]


async def test_subscription_before_setup(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    init_integration: MockConfigEntry,
) -> None:
    """Test a card that opens while the integration isn't loaded."""
    await hass.config_entries.async_unload(init_integration.entry_id)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "home_notes/subscribe"})
    assert (await client.receive_json())["success"]
    unloaded = {
        "version": 1,
        "event": "board",
        "ready": False,
        "configured": True,
        "restricted": False,
        "notes": [],
    }
    assert (await client.receive_json())["event"] == unloaded

    # The card says how to add it when it's gone, and comes back once it's added
    await hass.config_entries.async_remove(init_integration.entry_id)
    removed = (await client.receive_json())["event"]
    assert removed == {**unloaded, "configured": False}
    await hass.config_entries.async_add(
        MockConfigEntry(domain=DOMAIN, title="Home notes")
    )
    assert (await client.receive_json())["event"] == unloaded
    assert (await client.receive_json())["event"] == {**unloaded, "ready": True}
