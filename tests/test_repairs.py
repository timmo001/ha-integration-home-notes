"""Test stored notes that can't be read, with real files."""

from http import HTTPStatus
import json
from pathlib import Path
from typing import Any

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.home_notes import ISSUE_NOTES_UNREADABLE
from custom_components.home_notes.const import DOMAIN

from .conftest import Call


@pytest.fixture
def hass_storage() -> dict[str, Any]:
    """Keep the store real: the test package's stand-in never opens a file."""
    return {}


@pytest.fixture
def hass_config_dir(hass_tmp_config_dir: str, stored: dict[str, Any] | None) -> str:
    """Start with stored notes, or with something there that can't be opened."""
    path = Path(hass_tmp_config_dir, ".storage", DOMAIN)
    path.parent.mkdir()
    if stored is None:
        path.mkdir()
    else:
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


@pytest.mark.parametrize("stored", [None])
async def test_disk_fails(
    hass: HomeAssistant,
    issue_registry: ir.IssueRegistry,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test that the file is left alone when it's the disk that fails."""
    mock_config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(mock_config_entry.entry_id)
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    assert [file.name for file in stored_files(hass)] == [DOMAIN]
    assert not issue_registry.async_get_issue(DOMAIN, ISSUE_NOTES_UNREADABLE)
