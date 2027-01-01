"""Test the actions and the rules of the board."""

from datetime import date, timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    MockUser,
    async_fire_time_changed,
)

from custom_components.home_notes.board import SIGNAL_BOARD_UPDATE, BoardUpdate
from custom_components.home_notes.const import CONF_MAX_NOTES, CONF_RESTRICT_CHANGES

from .conftest import Call

pytestmark = pytest.mark.usefixtures("init_integration")


@pytest.fixture
def updates(hass: HomeAssistant) -> list[BoardUpdate]:
    """Collect what the board tells."""
    updates: list[BoardUpdate] = []

    @callback
    def collect(update: BoardUpdate) -> None:
        updates.append(update)

    async_dispatcher_connect(hass, SIGNAL_BOARD_UPDATE, collect)
    return updates


def event_types(updates: list[BoardUpdate]) -> list[str]:
    """Return the events of the updates."""
    return [event.value for update in updates for event, _note in update.events]


@pytest.mark.parametrize(
    ("data", "error"),
    [
        ({}, "title_or_message_required"),
        ({"title": " ", "message": None}, "title_or_message_required"),
        ({"title": "a" * 121}, "too_long"),
        ({"title": ["a"]}, "invalid_text"),
        ({"title": "a", "type": "chore"}, "unknown_option"),
        ({"title": "a", "status": "done"}, "unknown_option"),
        ({"title": "a", "category": "Front doors"}, "invalid_category"),
        ({"title": "a", "icon": "door"}, "invalid_icon"),
        ({"title": "a", "color": "ff8800"}, "invalid_color"),
        ({"title": "a", "color": "red;background:url(//example.com)"}, "invalid_color"),
        ({"title": "a", "link": "//example.com"}, "invalid_link"),
        ({"title": "a", "link": "/\\example.com"}, "invalid_link"),
        ({"title": "a", "link": "/\t/example.com"}, "invalid_link"),
        ({"title": "a", "link": "javascript:alert(1)"}, "invalid_link"),
        ({"title": "a", "link": "https:///example.com"}, "invalid_link"),
        ({"title": "a", "progress": "half"}, "invalid_number"),
        ({"title": "a", "progress": "nan"}, "invalid_number"),
        ({"title": "a", "progress_max": 0}, "invalid_number"),
        ({"title": "a", "ends_at": "soon"}, "invalid_time"),
        ({"title": "a", "expires_in": "soon"}, "invalid_duration"),
        ({"title": "a", "expires_in": {"hours": -1}}, "end_in_past"),
        ({"title": "a", "expires_at": "2000-01-01T00:00:00Z"}, "end_in_past"),
        (
            {"title": "a", "expires_in": 60, "expires_at": "2100-01-01T00:00:00Z"},
            "two_ends",
        ),
        ({"title": "a", "look": "plain"}, "look_without_settings"),
        ({"title": "a", "look": {"buttons": ["done"]}}, "invalid_look"),
        ({"title": "a", "look": {"color": "url(//example.com)"}}, "invalid_look"),
        ({"title": "a", "look": {"text_lines": True}}, "invalid_look"),
    ],
)
async def test_refused(call: Call, data: dict[str, Any], error: str) -> None:
    """Test that a note with a wrong value is refused, and says why."""
    with pytest.raises(ServiceValidationError) as err:
        await call("add_note", **data)
    assert err.value.translation_key == error
    assert "{" not in str(err.value)
    assert (await call("get_notes"))["notes"] == []


async def test_every_field(call: Call, get_note: Call, hass: HomeAssistant) -> None:
    """Test that every field is kept as it was sent."""
    await hass.config.async_set_time_zone("Europe/Amsterdam")
    fields = {
        "type": "progress",
        "level": "success",
        "status": "known",
        "title": "Washing machine",
        "message": "Spinning.\n<b>{{ 1 + 1 }}</b>",
        "tag": "washing_machine",
        "category": "appliances",
        "source": "Laundry room",
        "link": "https://example.com/a?b=c",
        "link_label": "Open",
        "progress": 72,
        "progress_max": 90.5,
        "icon": "mdi:washing-machine",
        "color": "#Ff8800",
        "look": {
            "icon": "none",
            "color": "secondary-text",
            "box": "plain",
            "text_lines": 10,
            "title": False,
        },
    }
    await call(
        "add_note",
        **fields,
        ends_at="2100-01-01 12:00:00",
        expires_at="2100-01-01T12:00:00Z",
    )
    note = await get_note()
    assert {key: note[key] for key in fields} == fields
    # A time without a time zone is in the home's
    assert note["ends_at"] == "2100-01-01T11:00:00+00:00"
    assert note["expires_at"] == "2100-01-01T12:00:00+00:00"


async def test_same_tag(
    call: Call,
    get_note: Call,
    updates: list[BoardUpdate],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test sending a note again with the same tag."""
    door = {"tag": "door", "title": "Front door is open", "level": "warning"}
    note_id = (await call("add_note", **door, message="Since 18:02."))["note_id"]
    first = await get_note()

    # The same again changes nothing
    freezer.tick(60)
    await call("add_note", **door, message="Since 18:02.")
    assert await get_note() == first
    assert event_types(updates) == ["added"]

    # What isn't given is cleared
    assert (await call("add_note", **door))["note_id"] == note_id
    note = await get_note()
    assert note["message"] is None
    assert note["created"] == first["created"]
    assert note["updated"] > first["updated"]

    # Known stays known, until it's more serious or asked to open
    await call("update_note", tag="door", status="known")
    await call("add_note", **door, message="Still.")
    assert (await get_note())["status"] == "known"
    await call("add_note", **{**door, "level": "error"})
    assert (await get_note())["status"] == "open"
    await call("update_note", tag="door", status="known")
    await call("add_note", **{**door, "level": "error"}, status="open")
    assert (await get_note())["status"] == "open"

    # Opened by hand is no news, but more serious is, through either action
    await call("update_note", tag="door", status="known", level="warning")
    await call("update_note", tag="door", status="open")
    await call("update_note", tag="door", status="known")
    await call("update_note", tag="door", level="error")
    assert (await get_note())["status"] == "open"

    # Done opens again, even when the rest is the same
    await call("update_note", tag="door", status="done")
    assert (await get_note())["done_at"] is not None
    await call("add_note", **{**door, "level": "error"})
    note = await get_note()
    assert (note["status"], note["done_at"]) == ("open", None)
    assert event_types(updates) == [
        "added",
        "updated",
        "known",
        "updated",
        "reopened",
        "known",
        "reopened",
        "known",
        "updated",
        "known",
        "reopened",
        "done",
        "reopened",
    ]


async def test_ends(
    call: Call,
    get_note: Call,
    updates: list[BoardUpdate],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test when a note ends."""
    freezer.move_to("2027-01-01T12:00:00Z")
    message = {"type": "message", "tag": "dinner", "message": "Dinner's at seven."}
    tomorrow = "2027-01-02T12:00:00+00:00"

    async def ends() -> str | None:
        return (await get_note())["expires_at"]

    # A message gets the default end, and keeps it when it's sent again
    await call("add_note", **message)
    assert await ends() == tomorrow
    assert "default_end" not in await get_note()
    freezer.tick(3600)
    await call("add_note", **message)
    assert await ends() == tomorrow
    assert len(updates) == 1

    # Asking for no end is a difference
    await call("add_note", **message, expires_at="never")
    assert await ends() is None
    assert event_types(updates) == ["added", "updated"]
    await call("update_note", tag="dinner", expires_in={"hours": 1})
    assert await ends() == "2027-01-01T14:00:00+00:00"
    await call("update_note", tag="dinner", expires_at=None)
    assert await ends() is None
    await call("update_note", tag="dinner", expires_in="")
    assert await ends() is None

    # The same again with `expires_in` only stays for longer
    await call("add_note", **message, expires_in=3600)
    updated = (await get_note())["updated"]
    updates.clear()
    freezer.tick(60)
    await call("add_note", **message, expires_in=3600)
    assert await ends() == "2027-01-01T14:01:00+00:00"
    assert (await get_note())["updated"] == updated
    assert [len(update.changed) for update in updates] == [1]
    assert event_types(updates) == []


async def test_gone_by_itself(
    hass: HomeAssistant,
    call: Call,
    updates: list[BoardUpdate],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that each kind of note goes when its time comes, and not before."""

    async def titles_after(**delta: float) -> list[str]:
        freezer.tick(timedelta(**delta))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        return [note["title"] for note in (await call("get_notes"))["notes"]]

    await call("add_note", title="alert")
    await call("add_note", title="forever", type="message", expires_at="never")
    await call("add_note", title="message", type="message")
    await call("add_note", title="done", tag="done")
    await call("update_note", tag="done", status="done")
    await call("add_note", title="hour", expires_in={"hours": 1})
    await call(
        "add_note", title="long", expires_at=dt_util.utcnow() + timedelta(days=60)
    )
    updates.clear()

    everything = ["alert", "forever", "message", "done", "hour", "long"]
    assert await titles_after(minutes=59) == everything
    everything.remove("hour")
    assert await titles_after(minutes=2) == everything
    everything.remove("done")
    assert await titles_after(hours=11) == everything
    everything.remove("message")
    assert await titles_after(hours=12) == everything
    assert await titles_after(days=28) == everything
    # Nobody touched these for 30 days. The last has an end of its own
    assert await titles_after(days=2) == ["long"]
    assert event_types(updates) == ["expired"] * 5


async def test_sent_again_stays(
    hass: HomeAssistant,
    call: Call,
    get_note: Call,
    updates: list[BoardUpdate],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Test that a known note that's sent every day isn't cleaned up."""
    note = {"title": "The printer is offline", "tag": "printer"}
    await call("add_note", **note, status="known")
    first = await get_note()
    for _ in range(40):
        freezer.tick(timedelta(days=1))
        async_fire_time_changed(hass)
        await call("add_note", **note)
    assert await get_note() == first
    assert event_types(updates) == ["added"]

    freezer.tick(timedelta(days=30))
    async_fire_time_changed(hass)
    assert (await call("get_notes"))["notes"] == []


async def test_update(call: Call, get_note: Call) -> None:
    """Test changing and clearing the fields of a note."""
    note_id = (
        await call(
            "add_note",
            title="Washing machine",
            message="Spinning.",
            tag="washer",
            progress=72,
            look={"box": "plain"},
        )
    )["note_id"]
    await call("update_note", tag="washer", message="", progress=None, look="")
    note = await get_note()
    assert (note["message"], note["progress"], note["look"]) == (None, None, None)
    assert note["title"] == "Washing machine"

    # A known note opens again only when it gets more serious
    await call("update_note", tag="washer", status="known")
    await call("update_note", tag="washer", progress=80)
    assert (await get_note())["status"] == "known"
    await call("update_note", tag="washer", level="error")
    assert (await get_note())["status"] == "open"

    # With an ID, the tag is a field like any other
    await call("update_note", note_id=note_id, tag="laundry")
    assert (await get_note())["tag"] == "laundry"
    await call("add_note", title="Dryer", tag="dryer")

    for data, error in (
        ({"tag": "laundry", "title": ""}, "title_or_message_required"),
        ({"tag": "laundry", "type": None}, "cannot_clear"),
        ({"tag": "laundry", "level": ""}, "cannot_clear"),
        ({"tag": "laundry", "status": None}, "cannot_clear"),
        ({"note_id": note_id, "tag": "dryer"}, "tag_in_use"),
        ({"tag": "washer", "title": "a"}, "note_not_found"),
        ({"title": "a"}, "note_id_or_tag_required"),
    ):
        with pytest.raises(ServiceValidationError) as err:
            await call("update_note", **data)
        assert err.value.translation_key == error


async def test_get_and_remove(call: Call, updates: list[BoardUpdate]) -> None:
    """Test finding notes, and removing one or the done ones."""
    await call("add_note", title="a", tag="a", category="doors")
    await call("add_note", title="b", tag="b", category="family", type="message")
    await call("add_note", title="c", tag="c")
    await call("add_note", title="d", tag="d")
    for tag in ("a", "c"):
        await call("update_note", tag=tag, status="done")

    async def titles(**filters: Any) -> str:
        notes = (await call("get_notes", **filters))["notes"]
        return "".join(note["title"] for note in notes)

    assert await titles() == "abcd"
    assert await titles(status="done") == "ac"
    assert await titles(status=["done", "open"], category="doors") == "a"
    assert await titles(type="message") == "b"

    updates.clear()
    await call("remove_done_notes")
    await call("remove_note", tag="b")
    assert await titles() == "d"
    assert event_types(updates) == ["removed"] * 3


@pytest.mark.parametrize("options", [{CONF_MAX_NOTES: 3}])
async def test_full(call: Call, freezer: FrozenDateTimeFactory) -> None:
    """Test what makes room on a full board: done, then known, never open."""

    async def add(title: str, **data: Any) -> str:
        freezer.tick(1)
        await call("add_note", title=title, tag=title, **data)
        notes = (await call("get_notes"))["notes"]
        return "".join(note["title"] for note in notes)

    await add("a", status="known")
    await add("b")
    await add("c")
    await call("update_note", tag="c", status="done")
    assert await add("d") == "abd"
    assert await add("e") == "bde"
    with pytest.raises(ServiceValidationError) as err:
        await add("f")
    assert err.value.translation_key == "board_full"
    # One that takes another's place needs no room
    assert await add("b", message="Again.") == "bde"


@pytest.mark.parametrize("options", [{}, {CONF_RESTRICT_CHANGES: True}])
async def test_who_may_change(
    call: Call,
    get_note: Call,
    options: dict[str, Any],
    hass_admin_user: MockUser,
    hass_read_only_user: MockUser,
    hass: HomeAssistant,
) -> None:
    """Test the option that protects other people's notes."""
    sam = MockUser(id="sam", name="Sam").add_to_hass(hass)
    other = hass_read_only_user.id
    await call("add_note", user_id=sam.id, title="Hi", tag="hi")
    assert (await get_note())["sender"] == {"user_id": "sam", "name": "Sam"}
    await call("update_note", user_id=sam.id, tag="hi", title="Hello")
    await call("update_note", user_id=hass_admin_user.id, tag="hi", status="done")
    # Whoever changes a note doesn't become its sender
    assert (await get_note())["sender"]["user_id"] == "sam"

    await call("remove_done_notes", user_id=other)
    if not options:
        assert (await call("get_notes"))["notes"] == []
        return

    # Somebody who isn't there anymore may not either
    for user_id in (other, "gone"):
        for action, data in (
            ("add_note", {"title": "Mine now"}),
            ("update_note", {"status": "known"}),
            ("remove_note", {}),
        ):
            with pytest.raises(ServiceValidationError) as err:
                await call(action, user_id=user_id, tag="hi", **data)
            assert err.value.translation_key == "not_allowed"
            assert "{" not in str(err.value)
    assert (await get_note())["title"] == "Hello"

    # An automation has no person behind it, and neither does a system account
    await call("update_note", tag="hi", status="open")
    system = await hass.auth.async_create_system_user("Other system")
    await call("add_note", user_id=system.id, tag="hi", title="From a system")
    assert (await get_note())["sender"] is None


async def test_not_loaded(
    hass: HomeAssistant, call: Call, init_integration: MockConfigEntry
) -> None:
    """Test that the actions say so when the integration isn't loaded."""
    await hass.config_entries.async_unload(init_integration.entry_id)
    with pytest.raises(ServiceValidationError) as err:
        await call("get_notes")
    assert err.value.translation_key == "not_loaded"


@pytest.mark.parametrize("today", ["2027-01-04", date(2027, 1, 4)])
async def test_ends_with_the_day(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    init_integration: MockConfigEntry,
    call: Call,
    get_note: Call,
    today: str | date,
) -> None:
    """Test that a date without a time is the end of that day at home."""
    await hass.config.async_set_time_zone("America/Los_Angeles")
    freezer.move_to("2027-01-04 12:00:00-08:00")
    await call("add_note", title="Bins", expires_at=today)
    assert (await get_note())["expires_at"] == "2027-01-05T07:59:59+00:00"
