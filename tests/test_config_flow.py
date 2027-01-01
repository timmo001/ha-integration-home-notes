"""Test the config and options flow."""

from homeassistant.config_entries import SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.home_notes.const import DEFAULT_OPTIONS, DOMAIN

from .conftest import Call


async def test_setup(hass: HomeAssistant) -> None:
    """Test that one press adds the board, and there's only one."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home notes"

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_options(
    hass: HomeAssistant, init_integration: MockConfigEntry, call: Call
) -> None:
    """Test that changed options count right away."""
    await call("add_note", title="a")
    options = hass.config_entries.options
    result = await options.async_init(init_integration.entry_id)
    assert result["type"] is FlowResultType.FORM
    result = await options.async_configure(
        result["flow_id"], {**DEFAULT_OPTIONS, "max_notes": 0}
    )
    assert result["errors"] == {"max_notes": "max_notes_range"}
    result = await options.async_configure(
        result["flow_id"], {**DEFAULT_OPTIONS, "max_notes": 10.0, "done_hours": 1.0}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert init_integration.options["done_hours"] == 1
    await hass.async_block_till_done()
    for _ in range(9):
        await call("add_note", title="a")
    with pytest.raises(Exception, match="10 notes are open and the limit is 10"):
        await call("add_note", title="a")
