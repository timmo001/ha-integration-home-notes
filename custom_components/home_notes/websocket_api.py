"""The subscription the card reads the board with."""

from typing import Any, Final

from homeassistant.components import websocket_api
from homeassistant.config_entries import (
    SIGNAL_CONFIG_ENTRY_CHANGED,
    ConfigEntry,
    ConfigEntryChange,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.util.signal_type import SignalType
import probatio

from .board import SIGNAL_BOARD_UPDATE, Board, BoardUpdate
from .const import DOMAIN

API_VERSION: Final = 1

# Sent with the board when it loads, and with None when it unloads
SIGNAL_BOARD: Final = SignalType[Board | None](f"{DOMAIN}_board")


@callback
def async_setup_websocket_api(hass: HomeAssistant) -> None:
    """Register the subscription."""
    websocket_api.async_register_command(hass, websocket_subscribe)


@callback
def async_send_board(hass: HomeAssistant, board: Board | None) -> None:
    """Tell the open cards that the board loaded or unloaded."""
    async_dispatcher_send(hass, SIGNAL_BOARD, board)


@websocket_api.websocket_command({probatio.Required("type"): f"{DOMAIN}/subscribe"})
@callback
def websocket_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send the whole board, then what changes on it."""

    @callback
    def send(event: str, **data: Any) -> None:
        connection.send_message(
            websocket_api.event_message(
                msg["id"], {"version": API_VERSION, "event": event, **data}
            )
        )

    @callback
    def send_board(board: Board | None) -> None:
        send(
            "board",
            ready=board is not None,
            configured=bool(hass.config_entries.async_entries(DOMAIN)),
            restricted=board is not None and board.restricted,
            notes=[note.as_dict() for note in board.notes] if board else [],
        )

    @callback
    def send_update(update: BoardUpdate) -> None:
        if update.removed:
            send("removed", note_ids=[note.note_id for note in update.removed])
        if update.changed:
            send("changed", notes=[note.as_dict() for note in update.changed])

    @callback
    def send_configured(change: ConfigEntryChange, entry: ConfigEntry) -> None:
        if entry.domain == DOMAIN and change is not ConfigEntryChange.UPDATED:
            send_board(None)

    disconnects = (
        async_dispatcher_connect(hass, SIGNAL_BOARD, send_board),
        async_dispatcher_connect(hass, SIGNAL_BOARD_UPDATE, send_update),
        # An entry isn't loaded yet when it's added, and not anymore when it's removed
        async_dispatcher_connect(hass, SIGNAL_CONFIG_ENTRY_CHANGED, send_configured),
    )

    @callback
    def unsubscribe() -> None:
        for disconnect in disconnects:
            disconnect()

    connection.subscriptions[msg["id"]] = unsubscribe
    connection.send_result(msg["id"])
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    send_board(entries[0].runtime_data if entries else None)
