"""Home notes: a board for the home that anything can send a note to."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .board import Board, BoardStore
from .const import DOMAIN
from .services import async_setup_services
from .websocket_api import async_send_board, async_setup_websocket_api

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.EVENT,
    Platform.NOTIFY,
    Platform.SENSOR,
]

type HomeNotesConfigEntry = ConfigEntry[Board]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions and the subscription."""
    async_setup_services(hass)
    async_setup_websocket_api(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: HomeNotesConfigEntry) -> bool:
    """Load the board."""
    board = Board(hass, entry.options)
    try:
        await board.async_load()
    except (HomeAssistantError, KeyError, TypeError, ValueError) as err:
        # The file is left as it is
        raise ConfigEntryError(
            translation_domain=DOMAIN, translation_key="storage_unreadable"
        ) from err
    entry.runtime_data = board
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
    await BoardStore(hass).async_remove()
