"""What happens to the notes, for automations."""

from typing import override

from homeassistant.components.event import EventEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HomeNotesConfigEntry
from .board import BoardUpdate
from .const import NoteEvent
from .entity import HomeNotesBoardEntity

PARALLEL_UPDATES = 0

# These are recorded, so a note's message isn't among them
ATTRIBUTES = ("note_id", "tag", "type", "level", "category", "title", "source")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HomeNotesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the event entity."""
    async_add_entities([NoteEventEntity(entry, "note")])


class NoteEventEntity(HomeNotesBoardEntity, EventEntity):
    """The last thing that happened to a note."""

    def __init__(self, entry: HomeNotesConfigEntry, key: str) -> None:
        """Initialize the entity."""
        super().__init__(entry, key)
        self._attr_event_types = list(NoteEvent)

    @callback
    @override
    def _on_update(self, update: BoardUpdate) -> None:
        """Tell each thing that happened."""
        for event, note in update.events:
            data = note.as_dict()
            self._trigger_event(event, {key: data[key] for key in ATTRIBUTES})
            self.async_write_ha_state()
