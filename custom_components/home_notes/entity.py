"""The base of the Home notes entities."""

from typing import override

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from . import HomeNotesConfigEntry
from .board import SIGNAL_BOARD_UPDATE, BoardUpdate
from .const import DOMAIN


class HomeNotesEntity(Entity):
    """An entity of the board."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: HomeNotesConfigEntry, key: str) -> None:
        """Initialize the entity."""
        self._board = entry.runtime_data
        self._attr_translation_key = key
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name="Home notes",
            entry_type=DeviceEntryType.SERVICE,
        )


class HomeNotesBoardEntity(HomeNotesEntity):
    """An entity that follows the board."""

    @override
    async def async_added_to_hass(self) -> None:
        """Follow the board."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(self.hass, SIGNAL_BOARD_UPDATE, self._on_update)
        )

    @callback
    def _on_update(self, update: BoardUpdate) -> None:
        """Handle a change on the board."""
        self.async_write_ha_state()
