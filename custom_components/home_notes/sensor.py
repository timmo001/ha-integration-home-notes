"""The number of open notes."""

from typing import override

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HomeNotesConfigEntry
from .const import NoteStatus
from .entity import HomeNotesBoardEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HomeNotesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensor."""
    async_add_entities([OpenNotesSensor(entry, "open_notes")])


class OpenNotesSensor(HomeNotesBoardEntity, SensorEntity):
    """How many notes are open."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    @property
    @override
    def native_value(self) -> int:
        """Return the number of open notes."""
        return sum(note.status is NoteStatus.OPEN for note in self._board.notes)
