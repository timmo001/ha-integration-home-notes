"""The actions of Home notes."""

from enum import StrEnum
from typing import TYPE_CHECKING, Final

from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.helpers import config_validation as cv
import probatio

from .board import Board, async_get_caller
from .const import DOMAIN, NoteField, NoteStatus, NoteType
from .note import Note, invalid

if TYPE_CHECKING:
    from . import HomeNotesConfigEntry


class HomeNotesService(StrEnum):
    """The actions."""

    ADD_NOTE = "add_note"
    GET_NOTES = "get_notes"
    REMOVE_DONE_NOTES = "remove_done_notes"
    REMOVE_NOTE = "remove_note"
    UPDATE_NOTE = "update_note"


class HomeNotesServiceArgument(StrEnum):
    """What the actions take beside the fields of a note."""

    NOTE_ID = "note_id"


# The board checks the values, so that every error is translated
ADD_NOTE_SCHEMA: Final = probatio.Schema(
    {probatio.Optional(field.value): object for field in NoteField}
)
UPDATE_NOTE_SCHEMA: Final = ADD_NOTE_SCHEMA.extend(
    {probatio.Optional(HomeNotesServiceArgument.NOTE_ID.value): cv.string}
)
REMOVE_NOTE_SCHEMA: Final = probatio.Schema(
    {
        probatio.Optional(HomeNotesServiceArgument.NOTE_ID.value): cv.string,
        probatio.Optional(NoteField.TAG.value): cv.string,
    }
)
GET_NOTES_SCHEMA: Final = probatio.Schema(
    {
        probatio.Optional(NoteField.STATUS.value): probatio.All(
            cv.ensure_list, [probatio.Coerce(NoteStatus)]
        ),
        probatio.Optional(NoteField.TYPE.value): probatio.All(
            cv.ensure_list, [probatio.Coerce(NoteType)]
        ),
        probatio.Optional(NoteField.CATEGORY.value): probatio.All(
            cv.ensure_list, [cv.string]
        ),
    }
)


def _get_board(hass: HomeAssistant) -> Board:
    """Return the board."""
    entries: list[HomeNotesConfigEntry] = hass.config_entries.async_loaded_entries(
        DOMAIN
    )
    if not entries:
        raise invalid("not_loaded")
    return entries[0].runtime_data


async def _add_note(call: ServiceCall) -> ServiceResponse:
    """Add a note."""
    caller = await async_get_caller(call.hass, call.context)
    note = _get_board(call.hass).async_add(call.data, caller)
    return {"note_id": note.note_id} if call.return_response else None


async def _update_note(call: ServiceCall) -> None:
    """Change a note."""
    caller = await async_get_caller(call.hass, call.context)
    data = dict(call.data)
    note_id = data.pop(HomeNotesServiceArgument.NOTE_ID, None)
    # Beside a note ID, a tag is the note's new one
    tag = None if note_id else data.pop(NoteField.TAG, None)
    _get_board(call.hass).async_update(note_id, tag, data, caller)


async def _remove_note(call: ServiceCall) -> None:
    """Remove a note."""
    caller = await async_get_caller(call.hass, call.context)
    _get_board(call.hass).async_remove(
        call.data.get(HomeNotesServiceArgument.NOTE_ID),
        call.data.get(NoteField.TAG),
        caller,
    )


async def _remove_done_notes(call: ServiceCall) -> None:
    """Remove the done notes."""
    caller = await async_get_caller(call.hass, call.context)
    _get_board(call.hass).async_remove_done(caller)


@callback
def _get_notes(call: ServiceCall) -> ServiceResponse:
    """Return the notes that fit."""
    return {
        "notes": [
            note
            for note in map(Note.as_dict, _get_board(call.hass).notes)
            if all(note[field] in allowed for field, allowed in call.data.items())
        ]
    }


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    hass.services.async_register(
        DOMAIN,
        HomeNotesService.ADD_NOTE,
        _add_note,
        schema=ADD_NOTE_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, HomeNotesService.UPDATE_NOTE, _update_note, schema=UPDATE_NOTE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, HomeNotesService.REMOVE_NOTE, _remove_note, schema=REMOVE_NOTE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN,
        HomeNotesService.REMOVE_DONE_NOTES,
        _remove_done_notes,
        schema=probatio.Schema({}),
    )
    hass.services.async_register(
        DOMAIN,
        HomeNotesService.GET_NOTES,
        _get_notes,
        schema=GET_NOTES_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
