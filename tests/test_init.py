"""Test keeping the notes."""

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
import pytest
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


@pytest.mark.parametrize(
    "stored",
    [
        {"version": 1, "minor_version": 1, "data": {"notes": [{"title": "a"}]}},
        {"version": 2, "minor_version": 1, "data": {}},
    ],
)
async def test_unreadable(
    hass: HomeAssistant,
    hass_storage: dict[str, Any],
    mock_config_entry: MockConfigEntry,
    stored: dict[str, Any],
) -> None:
    """Test that a store that can't be read is left alone."""
    hass_storage[DOMAIN] = {"key": DOMAIN, **stored}
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    assert hass_storage[DOMAIN]["data"] == stored["data"]
