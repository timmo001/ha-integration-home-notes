"""Test the tools Assist gets."""

from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.homeassistant.exposed_entities import (
    async_expose_entity,
)
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr, llm
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockUser,
)

from .conftest import Call

ASSISTANT = "conversation"
TOOLS = {"home_notes__add_note", "home_notes__get_notes"}


@pytest.fixture(autouse=True)
async def setup_llm(hass: HomeAssistant) -> None:
    """Set up what gives an assistant its tools."""
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "llm", {})


async def get_api(
    hass: HomeAssistant,
    api_id: str = llm.LLM_API_ASSIST,
    assistant: str = ASSISTANT,
    user_id: str | None = None,
    device_id: str | None = None,
) -> llm.APIInstance:
    """Return what an assistant gets."""
    context = llm.LLMContext(
        platform="test",
        context=Context(user_id=user_id),
        language="en",
        assistant=assistant,
        device_id=device_id,
    )
    return await llm.async_get_api(hass, api_id, context)


async def use(api: llm.APIInstance, name: str, **args: Any) -> Any:
    """Return what a tool answers."""
    (tool,) = (tool for tool in api.tools if tool.name == f"home_notes__{name}")
    result = await tool.async_call(
        api.api.hass, llm.ToolInput(tool.name, args), api.llm_context
    )
    assert isinstance(result, llm.ToolResult)
    assert not result.error
    return result.data


def names(api: llm.APIInstance) -> set[str]:
    """Return the tools of Home notes an assistant gets."""
    return {tool.name for tool in api.tools if tool.name.startswith("home_notes")}


async def test_offered_when_exposed(
    hass: HomeAssistant, init_integration: MockConfigEntry, hass_admin_user: MockUser
) -> None:
    """Test that only an assistant that has the notify entity gets the tools."""
    assert not names(await get_api(hass))

    async_expose_entity(hass, ASSISTANT, "notify.home_notes", True)
    assert names(await get_api(hass)) == TOOLS
    assert not names(await get_api(hass, assistant="another"))
    assert not names(
        await get_api(
            hass, api_id=llm.LLM_API_HOME_ASSISTANT, user_id=hass_admin_user.id
        )
    )

    await hass.config_entries.async_unload(init_integration.entry_id)
    assert not names(await get_api(hass))


async def test_add_and_read(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
    hass_read_only_user: MockUser,
    call: Call,
) -> None:
    """Test leaving a note at a speaker, and reading the board."""
    async_expose_entity(hass, ASSISTANT, "notify.home_notes", True)
    speaker = device_registry.async_get_or_create(
        config_entry_id=init_integration.entry_id,
        identifiers={("test", "speaker")},
        name="Kitchen speaker " * 5,
    )
    device_registry.async_update_device(speaker.id, name_by_user="Kitchen speaker")
    at_speaker = await get_api(
        hass, user_id=hass_read_only_user.id, device_id=speaker.id
    )
    await use(at_speaker, "add_note", message="Dinner's at seven", title="Dinner")
    (note,) = (await call("get_notes"))["notes"]
    assert (note["type"], note["source"]) == ("message", "Kitchen speaker")
    assert note["sender"]["user_id"] == hass_read_only_user.id
    assert note["expires_at"] is not None

    # A name that's too long doesn't keep a note off the board
    device_registry.async_update_device(speaker.id, name_by_user=None)
    await use(at_speaker, "add_note", message="Long name")
    # Without a speaker, it's the person's
    in_app = await get_api(hass, user_id=hass_read_only_user.id)
    await use(in_app, "add_note", message="Bins are out")
    await call(
        "add_note", title="Washing", type="progress", progress=1, ends_at="2099-01-01"
    )
    await call("add_note", title="Seen", status="known")
    await call("add_note", title="Over", tag="over")
    await call("update_note", tag="over", status="done")

    notes = (await use(in_app, "get_notes"))["notes"]
    assert [note.get("title", note.get("message")) for note in notes] == [
        "Dinner",
        "Long name",
        "Bins are out",
        "Washing",
        "Seen",
    ]
    assert notes[0].pop("updated")
    assert notes[0].pop("expires_at")
    assert notes[0] == {
        "type": "message",
        "level": "info",
        "status": "open",
        "title": "Dinner",
        "message": "Dinner's at seven",
        "person": hass_read_only_user.name,
        "source": "Kitchen speaker",
    }
    (done,) = (await use(in_app, "get_notes", status="done"))["notes"]
    assert done["title"] == "Over"


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ({}, "2027-01-05T12:00:00-08:00"),
        ({"expires_at": "2027-01-07 18:00:00"}, "2027-01-07T18:00:00-08:00"),
        ({"expires_at": "2027-01-07"}, "2027-01-07T23:59:59-08:00"),
        ({"expires_at": "never"}, None),
    ],
)
async def test_end(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    init_integration: MockConfigEntry,
    get_note: Call,
    given: dict[str, str],
    expected: str | None,
) -> None:
    """Test that a given end is kept, and that the answer says when a note goes."""
    await hass.config.async_set_time_zone("America/Los_Angeles")
    freezer.move_to("2027-01-04 12:00:00-08:00")
    async_expose_entity(hass, ASSISTANT, "notify.home_notes", True)
    api = await get_api(hass)
    answer = await use(api, "add_note", message="The engineer comes", **given)
    assert answer == {"success": True, "expires_at": expected}
    stored = (await get_note())["expires_at"]
    assert (stored and dt_util.parse_datetime(stored)) == (
        expected and dt_util.parse_datetime(expected)
    )

    with pytest.raises(ServiceValidationError) as err:
        await use(api, "add_note", message="Too late", expires_at="2027-01-03")
    assert err.value.translation_key == "end_in_past"
