"""Fixtures for the Home notes tests."""

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.core import Context, HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_notes.const import DOMAIN

type Call = Callable[..., Awaitable[Any]]


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components."""


@pytest.fixture
def options() -> dict[str, Any]:
    """Return the options of the entry, for a test to change."""
    return {}


@pytest.fixture
def mock_config_entry(options: dict[str, Any]) -> MockConfigEntry:
    """Return a Home notes entry."""
    return MockConfigEntry(domain=DOMAIN, title="Home notes", options=options)


@pytest.fixture
async def init_integration(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> MockConfigEntry:
    """Set up the integration."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    return mock_config_entry


@pytest.fixture
def call(hass: HomeAssistant) -> Call:
    """Return a way to call an action, as a person or not."""

    async def call_action(action: str, user_id: str | None = None, **data: Any) -> Any:
        return await hass.services.async_call(
            DOMAIN,
            action,
            data,
            blocking=True,
            context=Context(user_id=user_id),
            return_response=action in ("add_note", "get_notes"),
        )

    return call_action


@pytest.fixture
def get_note(call: Call) -> Call:
    """Return a way to get the only note on the board."""

    async def get() -> dict[str, Any]:
        (note,) = (await call("get_notes"))["notes"]
        return note

    return get
