"""The board: the notes, where they're kept, and the rules they follow."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Final, TypedDict, override

from homeassistant.core import CALLBACK_TYPE, Context, HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util
from homeassistant.util.signal_type import SignalType
from homeassistant.util.ulid import ulid_now

from .const import (
    CONF_DONE_HOURS,
    CONF_MAX_NOTES,
    CONF_MESSAGE_DAYS,
    CONF_RESTRICT_CHANGES,
    CONF_UNTOUCHED_DAYS,
    DEFAULT_OPTIONS,
    DOMAIN,
    SAVE_DELAY,
    NoteEvent,
    NoteField,
    NoteLevel,
    NoteStatus,
    NoteType,
)
from .note import Note, Sender, clean_fields, invalid, is_empty

STORAGE_VERSION: Final = 1
STORAGE_MINOR_VERSION: Final = 2

LONGEST_WAIT: Final = timedelta(hours=1)

SERIOUSNESS: Final = {
    NoteLevel.SUCCESS: 0,
    NoteLevel.INFO: 0,
    NoteLevel.WARNING: 1,
    NoteLevel.ERROR: 2,
}


@dataclass(frozen=True, kw_only=True, slots=True)
class BoardUpdate:
    """What changed on the board in one go."""

    changed: tuple[Note, ...] = ()
    removed: tuple[Note, ...] = ()
    events: tuple[tuple[NoteEvent, Note], ...] = ()


SIGNAL_BOARD_UPDATE: Final = SignalType[BoardUpdate](f"{DOMAIN}_update")


@dataclass(frozen=True, kw_only=True, slots=True)
class Caller:
    """Who is behind a call."""

    sender: Sender | None = None
    may_change_all: bool = True


async def async_get_caller(hass: HomeAssistant, context: Context | None) -> Caller:
    """Return who is behind a context."""
    if context is None or context.user_id is None:
        return Caller()
    user = await hass.auth.async_get_user(context.user_id)
    if user is None:
        return Caller(may_change_all=False)
    if user.system_generated:
        return Caller()
    return Caller(
        sender={"user_id": user.id, "name": user.name or ""},
        may_change_all=user.is_admin,
    )


class StoredBoard(TypedDict):
    """The board as it's stored."""

    notes: list[dict[str, Any]]


class BoardStore(Store[StoredBoard]):
    """Where the notes are kept."""

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the store."""
        super().__init__(
            hass, STORAGE_VERSION, DOMAIN, minor_version=STORAGE_MINOR_VERSION
        )

    @override
    async def _async_migrate_func(
        self,
        old_major_version: int,
        old_minor_version: int,
        old_data: StoredBoard,
    ) -> StoredBoard:
        """Migrate notes an older version stored."""
        if old_major_version == 1 and old_minor_version < 2:
            # A known note didn't say how serious it was when it was made known
            for note in old_data["notes"]:
                known = note["status"] == NoteStatus.KNOWN
                note["known_level"] = note["level"] if known else None
        return old_data

    async def async_set_aside(self) -> str:
        """Keep the file under another name, and return that name."""
        path = Path(self.path)
        kept = path.with_name(f"{path.name}.unreadable.{dt_util.now():%Y-%m-%d_%H%M%S}")
        await self.hass.async_add_executor_job(path.rename, kept)
        return kept.name


class Board:
    """The notes of a home."""

    def __init__(self, hass: HomeAssistant, options: Mapping[str, Any]) -> None:
        """Initialize the board."""
        options = {**DEFAULT_OPTIONS, **options}
        self.restricted: bool = options[CONF_RESTRICT_CHANGES]
        self._max_notes: int = options[CONF_MAX_NOTES]
        self._done_for = timedelta(hours=options[CONF_DONE_HOURS])
        self._messages_for = timedelta(days=options[CONF_MESSAGE_DAYS])
        self._untouched_for = timedelta(days=options[CONF_UNTOUCHED_DAYS])
        self._hass = hass
        self._notes: dict[str, Note] = {}
        self._store = BoardStore(hass)
        self._save_pending = False
        self._cancel_timer: CALLBACK_TYPE | None = None

    @property
    def notes(self) -> list[Note]:
        """Return the notes, oldest first."""
        return list(self._notes.values())

    async def async_load(self) -> None:
        """Load the notes, without those that ended in the meantime."""
        stored = await self._store.async_load()
        notes = [Note.from_stored(data) for data in (stored or {"notes": []})["notes"]]
        now = dt_util.utcnow()
        self._notes = {note.note_id: note for note in notes if self._ends(note) > now}
        # There can be too many after the limit was lowered
        for note in self._first_to_go()[: max(0, len(self._notes) - self._max_notes)]:
            del self._notes[note.note_id]
        if len(self._notes) < len(notes):
            self._save()
        self._set_timer()

    async def async_unload(self) -> None:
        """Stop the timer, and save what wasn't yet."""
        if self._cancel_timer:
            self._cancel_timer()
            self._cancel_timer = None
        if self._save_pending:
            await self._store.async_save(self._data_to_store())

    @callback
    def async_add(self, data: Mapping[str, Any], caller: Caller) -> Note:
        """Add a note, or put it in place of the one with the same tag."""
        cleaned = clean_fields(
            {field: value for field, value in data.items() if not is_empty(value)}
        )
        if cleaned.get(NoteField.STATUS) == NoteStatus.DONE:
            raise invalid(
                "unknown_option",
                field=NoteField.STATUS,
                options=f"{NoteStatus.OPEN}, {NoteStatus.KNOWN}",
            )
        now = dt_util.utcnow()
        default_end = (
            cleaned.get(NoteField.TYPE) == NoteType.MESSAGE
            and NoteField.EXPIRES_AT not in cleaned
        )
        if default_end:
            cleaned[NoteField.EXPIRES_AT] = now + self._messages_for
        note = Note(
            note_id=ulid_now(),
            created=now,
            updated=now,
            sender=caller.sender,
            default_end=default_end,
            **cleaned,
        )
        note = replace(note, known_level=_known_level(None, note))
        _check_has_words(note)

        if (old := self._find_tag(note.tag)) is None:
            removed = self._make_room()
            self._commit(
                changed=(note,),
                removed=removed,
                events=(
                    *((NoteEvent.REMOVED, gone) for gone in removed),
                    (NoteEvent.ADDED, note),
                ),
            )
            return note

        self._check_may_change(old, caller)
        note = replace(note, note_id=old.note_id, created=old.created)
        if NoteField.STATUS not in cleaned:
            note = replace(note, status=_status_after(old, note.level))
        note = replace(note, known_level=_known_level(old, note))
        if (
            replace(
                note,
                updated=old.updated,
                sender=old.sender,
                expires_at=old.expires_at,
                default_end=old.default_end,
                touched=old.touched,
            )
            != old
        ):
            self._commit(changed=(note,), events=((_event(old, note), note),))
            return note
        if note.expires_at == old.expires_at or (note.default_end and old.default_end):
            return self._touch(old)
        if is_empty(data.get(NoteField.EXPIRES_IN)):
            self._commit(changed=(note,), events=((NoteEvent.UPDATED, note),))
            return note
        # The same note with the same `expires_in`: it only stays for longer
        note = replace(old, expires_at=note.expires_at, default_end=False)
        self._commit(changed=(note,))
        return note

    @callback
    def async_update(
        self,
        note_id: str | None,
        tag: str | None,
        data: Mapping[str, Any],
        caller: Caller,
    ) -> Note:
        """Change the given fields of a note."""
        old = self._get(note_id, tag)
        self._check_may_change(old, caller)
        cleaned = clean_fields(data)
        status_given = NoteField.STATUS in cleaned
        for field in (NoteField.TYPE, NoteField.LEVEL, NoteField.STATUS):
            if field in cleaned and cleaned[field] is None:
                raise invalid("cannot_clear", field=field)
        same_tag = self._find_tag(cleaned.get(NoteField.TAG))
        if same_tag is not None and same_tag.note_id != old.note_id:
            raise invalid("tag_in_use", tag=cleaned[NoteField.TAG])
        if NoteField.EXPIRES_AT in cleaned:
            cleaned["default_end"] = False
        if not status_given and old.status is NoteStatus.KNOWN:
            level = cleaned.get(NoteField.LEVEL, old.level)
            cleaned[NoteField.STATUS] = _status_after(old, level)

        now = dt_util.utcnow()
        note = replace(old, **cleaned)
        _check_has_words(note)
        done_at = (old.done_at or now) if note.status is NoteStatus.DONE else None
        note = replace(note, done_at=done_at, known_level=_known_level(old, note))
        if note == old:
            return self._touch(old)
        note = replace(note, updated=now, touched=None)
        event = _event(old, note)
        if event is NoteEvent.REOPENED and status_given:
            # Somebody took back a done or a known, which is no news
            event = NoteEvent.UPDATED
        self._commit(changed=(note,), events=((event, note),))
        return note

    @callback
    def async_remove(
        self, note_id: str | None, tag: str | None, caller: Caller
    ) -> None:
        """Remove a note."""
        note = self._get(note_id, tag)
        self._check_may_change(note, caller)
        self._commit(removed=(note,), events=((NoteEvent.REMOVED, note),))

    @callback
    def async_remove_done(self, caller: Caller) -> None:
        """Remove the done notes the caller may remove."""
        self._take_off(
            NoteEvent.REMOVED,
            [
                note
                for note in self._notes.values()
                if note.status is NoteStatus.DONE and self._may_change(note, caller)
            ],
        )

    def _touch(self, note: Note) -> Note:
        """Remember that a note was sent again as it is, so it isn't cleaned up.

        Nobody is told, and it's only saved once a day with the default options.
        """
        now = dt_util.utcnow()
        if now - (note.touched or note.updated) >= self._untouched_for / 30:
            note = self._notes[note.note_id] = replace(note, touched=now)
            self._set_timer()
            self._save()
        return note

    def _get(self, note_id: str | None, tag: str | None) -> Note:
        """Return a note by its ID, or else its tag."""
        if note_id:
            note = self._notes.get(note_id)
        elif tag:
            note = self._find_tag(tag)
        else:
            raise invalid("note_id_or_tag_required")
        if note is None:
            raise invalid("note_not_found", note=note_id or tag or "")
        return note

    def _find_tag(self, tag: str | None) -> Note | None:
        """Return the note with a tag."""
        if tag is None:
            return None
        return next((note for note in self._notes.values() if note.tag == tag), None)

    def _may_change(self, note: Note, caller: Caller) -> bool:
        """Return if the caller may change or remove a note."""
        return (
            not self.restricted
            or caller.may_change_all
            or (
                caller.sender is not None
                and note.sender is not None
                and caller.sender["user_id"] == note.sender["user_id"]
            )
        )

    def _check_may_change(self, note: Note, caller: Caller) -> None:
        """Refuse a caller who may not change or remove a note."""
        if not self._may_change(note, caller):
            raise invalid("not_allowed" if note.sender else "not_allowed_no_sender")

    def _ends(self, note: Note) -> datetime:
        """Return when a note goes by itself."""
        ends = note.expires_at or (note.touched or note.updated) + self._untouched_for
        return min(ends, note.done_at + self._done_for) if note.done_at else ends

    def _first_to_go(self) -> list[Note]:
        """Return the notes that may make room: done ones, then known ones."""
        return sorted(
            (note for note in self._notes.values() if note.status != NoteStatus.OPEN),
            key=lambda note: (
                note.status is NoteStatus.KNOWN,
                note.done_at or note.updated,
            ),
        )

    def _make_room(self) -> tuple[Note, ...]:
        """Return the notes that have to go for a new one."""
        too_many = max(0, len(self._notes) + 1 - self._max_notes)
        first_to_go = self._first_to_go()
        if len(first_to_go) < too_many:
            raise invalid(
                "board_full",
                open=str(len(self._notes) - len(first_to_go)),
                limit=str(self._max_notes),
            )
        return tuple(first_to_go[:too_many])

    @callback
    def _expire(self, _now: datetime) -> None:
        """Remove the notes that ended."""
        self._cancel_timer = None
        now = dt_util.utcnow()
        self._take_off(
            NoteEvent.EXPIRED,
            [note for note in self._notes.values() if self._ends(note) <= now],
        )

    def _take_off(self, event: NoteEvent, notes: list[Note]) -> None:
        """Take notes off the board."""
        self._commit(
            removed=tuple(notes), events=tuple((event, note) for note in notes)
        )

    def _commit(
        self,
        *,
        changed: tuple[Note, ...] = (),
        removed: tuple[Note, ...] = (),
        events: tuple[tuple[NoteEvent, Note], ...] = (),
    ) -> None:
        """Put a change on the board, save it and tell everyone."""
        for note in removed:
            del self._notes[note.note_id]
        for note in changed:
            self._notes[note.note_id] = note
        self._set_timer()
        if not changed and not removed:
            return
        self._save()
        async_dispatcher_send(
            self._hass,
            SIGNAL_BOARD_UPDATE,
            BoardUpdate(changed=changed, removed=removed, events=events),
        )

    def _set_timer(self) -> None:
        """Wait for the next note that ends, but an hour at most.

        The clock can jump after a start, and a wait doesn't notice that.
        """
        if self._cancel_timer:
            self._cancel_timer()
            self._cancel_timer = None
        if self._notes:
            self._cancel_timer = async_track_point_in_utc_time(
                self._hass,
                self._expire,
                min(
                    dt_util.utcnow() + LONGEST_WAIT,
                    *map(self._ends, self._notes.values()),
                ),
            )

    def _save(self) -> None:
        """Save a moment from now.

        Every new delay starts the wait again, so a note that changes every
        second would keep the board from ever being saved.
        """
        if not self._save_pending:
            self._save_pending = True
            self._store.async_delay_save(
                self._data_to_store, SAVE_DELAY.total_seconds()
            )

    def _data_to_store(self) -> StoredBoard:
        """Return the board as it's stored."""
        self._save_pending = False
        return {"notes": [note.as_stored() for note in self._notes.values()]}


def _check_has_words(note: Note) -> None:
    """Refuse a note that says nothing."""
    if note.title is None and note.message is None:
        raise invalid("title_or_message_required")


def _status_after(old: Note, level: NoteLevel) -> NoteStatus:
    """Return the status of a note that's sent again without one."""
    if old.known_level and SERIOUSNESS[level] <= SERIOUSNESS[old.known_level]:
        return NoteStatus.KNOWN
    return NoteStatus.OPEN


def _known_level(old: Note | None, note: Note) -> NoteLevel | None:
    """Return the most serious a known note has been since it was made known."""
    if note.status is not NoteStatus.KNOWN:
        return None
    before = old.known_level if old else None
    return max(before or note.level, note.level, key=SERIOUSNESS.__getitem__)


def _event(old: Note, note: Note) -> NoteEvent:
    """Return what happened to a note that changed."""
    if note.status != old.status:
        if note.status is NoteStatus.KNOWN:
            return NoteEvent.KNOWN
        if note.status is NoteStatus.DONE:
            return NoteEvent.DONE
        return NoteEvent.REOPENED
    return NoteEvent.UPDATED
