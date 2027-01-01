"""The plain way in: anything that can notify can leave a message."""

from typing import Any, override

from homeassistant.components.notify import NotifyEntity, NotifyEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import HomeNotesConfigEntry
from .board import async_get_caller
from .const import NoteField, NoteType
from .entity import HomeNotesEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: HomeNotesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the notify entity."""
    async_add_entities([HomeNotesNotifyEntity(entry, "board")])


class HomeNotesNotifyEntity(HomeNotesEntity, NotifyEntity):
    """Puts what it's sent on the board."""

    _attr_name = None
    _attr_supported_features = NotifyEntityFeature.TITLE

    @override
    async def async_send_message(
        self, message: str, title: str | None = None, **kwargs: Any
    ) -> None:
        """Add a message to the board."""
        caller = await async_get_caller(self.hass, self._context)
        self._board.async_add(
            {
                NoteField.TYPE: NoteType.MESSAGE,
                NoteField.TITLE: title,
                NoteField.MESSAGE: message,
            },
            caller,
        )
