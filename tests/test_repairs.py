"""Test stored notes that can't be read, with real files."""

from http import HTTPStatus
import json
import logging
from pathlib import Path
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.home_notes import ISSUE_NOTES_UNREADABLE
from custom_components.home_notes.const import DOMAIN

from .conftest import Call


@pytest.fixture
def hass_storage() -> dict[str, Any]:
    """Keep the store real: the test package's stand-in never opens a file."""
    return {}


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str, stored: dict[str, Any]) -> str:
    """Start with stored notes."""
    path = Path(hass_tmp_config_dir, ".storage", DOMAIN)
    path.parent.mkdir()
    path.write_text(json.dumps(stored))
    return hass_tmp_config_dir


def stored_files(hass: HomeAssistant) -> list[Path]:
    """Return the files with notes."""
    return list(Path(hass.config.path(".storage")).glob(f"{DOMAIN}*"))


@pytest.mark.parametrize(
    "stored",
    [
        {"version": 1, "minor_version": 1, "data": {"notes": [{"title": "Words"}]}},
        {"version": 2, "minor_version": 1, "data": {"notes": []}},
    ],
)
async def test_unreadable_notes(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    issue_registry: ir.IssueRegistry,
    mock_config_entry: MockConfigEntry,
    stored: dict[str, Any],
    call: Call,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that the old file is kept, the board works, and the repair says so."""
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await call("add_note", title="New")
    assert len((await call("get_notes"))["notes"]) == 1
    (kept,) = stored_files(hass)
    assert kept.name.startswith(f"{DOMAIN}.unreadable.")
    assert json.loads(kept.read_text()) == stored
    assert "Words" not in caplog.text

    issue = issue_registry.async_get_issue(DOMAIN, ISSUE_NOTES_UNREADABLE)
    assert issue is not None
    assert issue.is_persistent
    assert issue.translation_placeholders == {"file": kept.name, "original": DOMAIN}

    # The next start reads the new board, and the repair waits until it's closed
    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    assert len((await call("get_notes"))["notes"]) == 1
    assert issue_registry.async_get_issue(DOMAIN, ISSUE_NOTES_UNREADABLE)

    assert await async_setup_component(hass, "repairs", {})
    client = await hass_client()
    flows = "/api/repairs/issues/fix"
    response = await client.post(
        flows, json={"handler": DOMAIN, "issue_id": ISSUE_NOTES_UNREADABLE}
    )
    assert response.status == HTTPStatus.OK
    step = await response.json()
    assert step["description_placeholders"]["file"] == kept.name
    response = await client.post(f"{flows}/{step['flow_id']}", json={})
    assert (await response.json())["type"] == "create_entry"
    assert not issue_registry.async_get_issue(DOMAIN, ISSUE_NOTES_UNREADABLE)
    assert kept.exists()


@pytest.mark.parametrize(
    "stored", [{"version": 1, "minor_version": 2, "data": {"notes": []}}]
)
async def test_disk_fails(
    hass: HomeAssistant,
    issue_registry: ir.IssueRegistry,
    mock_config_entry: MockConfigEntry,
    call: Call,
    get_note: Call,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Test that a failing disk is tried again, and the log says when it's over."""
    caplog.set_level(logging.INFO)
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await call("add_note", title="Stays")
    await hass.config_entries.async_unload(mock_config_entry.entry_id)

    async def retry() -> None:
        freezer.tick(60)
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)

    # A folder in place of the file can't be opened
    (file,) = stored_files(hass)
    notes = file.read_bytes()
    file.unlink()
    file.mkdir()
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await retry()
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert hass.states.get("sensor.home_notes_open_notes").state == STATE_UNAVAILABLE
    assert stored_files(hass) == [file]
    assert not issue_registry.async_get_issue(DOMAIN, ISSUE_NOTES_UNREADABLE)
    assert "The stored notes can't be read" in caplog.text
    assert "can be read again" not in caplog.text

    file.rmdir()
    file.write_bytes(notes)
    await retry()
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert (await get_note())["title"] == "Stays"
    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    assert caplog.text.count("The stored notes can be read again") == 1
