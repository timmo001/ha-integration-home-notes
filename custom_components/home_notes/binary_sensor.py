"""If an open note needs attention."""

from typing import override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HomeNotesConfigEntry
from .const import NoteLevel, NoteStatus
from .entity import HomeNotesBoardEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HomeNotesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensor."""
    async_add_entities([NeedsAttentionBinarySensor(entry, "needs_attention")])


class NeedsAttentionBinarySensor(HomeNotesBoardEntity, BinarySensorEntity):
    """If an open note is a warning or an error."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    @override
    def is_on(self) -> bool:
        """Return if an open note is a warning or an error."""
        return any(
            note.status is NoteStatus.OPEN
            and note.level in (NoteLevel.WARNING, NoteLevel.ERROR)
            for note in self._board.notes
        )
