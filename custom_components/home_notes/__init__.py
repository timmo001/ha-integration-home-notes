"""Home notes: a board for the home that anything can send a note to."""

import logging
from typing import Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.typing import ConfigType
from homeassistant.util.hass_dict import HassKey

from .board import Board, BoardStore
from .const import DOMAIN
from .services import async_setup_services
from .websocket_api import async_send_board, async_setup_websocket_api

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.EVENT,
    Platform.NOTIFY,
    Platform.SENSOR,
]

ISSUE_NOTES_UNREADABLE: Final = "notes_unreadable"

# There while the disk fails, so that the log says when it's over
DATA_DISK_FAILED: HassKey[bool] = HassKey(f"{DOMAIN}_disk_failed")

type HomeNotesConfigEntry = ConfigEntry[Board]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions and the subscription."""
    async_setup_services(hass)
    async_setup_websocket_api(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HomeNotesConfigEntry) -> bool:
    """Load the board."""
    board = entry.runtime_data = await _async_load_board(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    async_send_board(hass, board)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: HomeNotesConfigEntry) -> bool:
    """Put the board away."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    async_send_board(hass, None)
    await entry.runtime_data.async_unload()
    return True


async def async_remove_entry(hass: HomeAssistant, entry: HomeNotesConfigEntry) -> None:
    """Remove the stored notes."""
    hass.data.pop(DATA_DISK_FAILED, None)
    await BoardStore(hass).async_remove()
    ir.async_delete_issue(hass, DOMAIN, ISSUE_NOTES_UNREADABLE)


async def _async_load_board(hass: HomeAssistant, entry: HomeNotesConfigEntry) -> Board:
    """Return the board with its notes, or an empty one if they can't be read."""
    board = Board(hass, entry.options)
    try:
        await board.async_load()
    except (HomeAssistantError, KeyError, TypeError, ValueError) as err:
        if isinstance(err.__cause__, OSError):
            # The disk failed, which says nothing about the notes
            hass.data[DATA_DISK_FAILED] = True
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN, translation_key="storage_unreadable"
            ) from err
        kept_as = await BoardStore(hass).async_set_aside()
        # The error itself can have a note's words in it
        _LOGGER.warning(
            "The stored notes can't be read (%s), so the board starts empty. "
            "The old file is kept as %s",
            type(err).__name__,
            kept_as,
        )
        ir.async_create_issue(
            hass,
            DOMAIN,
            ISSUE_NOTES_UNREADABLE,
            is_fixable=True,
            is_persistent=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key=ISSUE_NOTES_UNREADABLE,
            translation_placeholders={"file": kept_as, "original": DOMAIN},
        )
        return Board(hass, entry.options)
    if hass.data.pop(DATA_DISK_FAILED, False):
        _LOGGER.info("The stored notes can be read again")
    return board
