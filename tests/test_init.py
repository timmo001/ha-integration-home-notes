"""Test keeping the notes."""

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.home_notes.const import CONF_MAX_NOTES, DOMAIN

from .conftest import Call


async def test_kept(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    init_integration: MockConfigEntry,
    call: Call,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that notes outlive a reload, but for those that ended meanwhile."""
    await call("add_note", title="Stays", look={"box": "plain"}, progress=0.5)
    await call("add_note", title="Hi", type="message", tag="hi")
    await call("add_note", title="Goes", expires_in=60)
    # A note that keeps changing doesn't hold up the save
    for progress in range(3):
        await call("update_note", tag="hi", progress=progress)
        freezer.tick(1)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert len(hass_storage[DOMAIN]["data"]["notes"]) == 3

    before = (await call("get_notes"))["notes"]
    await hass.config_entries.async_unload(init_integration.entry_id)
    freezer.tick(timedelta(hours=1))
    await hass.config_entries.async_setup(init_integration.entry_id)
    assert (await call("get_notes"))["notes"] == before[:2]

    # It's still known that nobody asked for this end
    await call("add_note", title="Hi", type="message", tag="hi", progress=2)
    assert (await call("get_notes"))["notes"] == before[:2]

    await hass.config_entries.async_remove(init_integration.entry_id)
    assert DOMAIN not in hass_storage


async def test_lower_limit_and_older_store(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    init_integration: MockConfigEntry,
    call: Call,
) -> None:
    """Test a lower limit than there are notes, in a store that's migrated."""
    await call("add_note", title="a", tag="a")
    await call("add_note", title="b", status="known")
    await call("add_note", title="c")
    await hass.config_entries.async_unload(init_integration.entry_id)
    hass_storage[DOMAIN]["minor_version"] = 0
    hass.config_entries.async_update_entry(
        init_integration, options={CONF_MAX_NOTES: 2}
    )
    await hass.config_entries.async_setup(init_integration.entry_id)
    notes = (await call("get_notes"))["notes"]
    assert [note["title"] for note in notes] == ["a", "c"]


async def test_known_level(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    init_integration: MockConfigEntry,
    call: Call,
    get_note: Call,
) -> None:
    """Test that a known note stays put away, from an older or a newer store too."""
    door = {"title": "Front door is open", "tag": "door"}
    await call("add_note", **door, level="warning", status="known")
    await hass.config_entries.async_unload(init_integration.entry_id)
    hass_storage[DOMAIN]["minor_version"] = 1
    (stored,) = hass_storage[DOMAIN]["data"]["notes"]
    del stored["known_level"]
    stored["from_a_newer_version"] = True
    await hass.config_entries.async_setup(init_integration.entry_id)

    for action, level, status in (
        ("add_note", "info", "known"),
        ("add_note", "warning", "known"),
        ("update_note", "success", "known"),
        ("update_note", "warning", "known"),
        ("add_note", "error", "open"),
    ):
        await call(action, **door, level=level)
        assert (await get_note())["status"] == status
