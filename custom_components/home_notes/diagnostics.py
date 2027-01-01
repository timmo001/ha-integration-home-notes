"""Diagnostics: counts and settings, never what a note says or who sent it."""

from collections import Counter
from typing import Any

from homeassistant.core import HomeAssistant

from . import HomeNotesConfigEntry
from .const import DEFAULT_OPTIONS


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: HomeNotesConfigEntry
) -> dict[str, Any]:
    """Return the diagnostics of the board."""
    notes = entry.runtime_data.notes
    return {
        "options": {
            option: entry.options.get(option, default)
            for option, default in DEFAULT_OPTIONS.items()
        },
        "notes": {
            "total": len(notes),
            "type": Counter(note.type.value for note in notes),
            "level": Counter(note.level.value for note in notes),
            "status": Counter(note.status.value for note in notes),
            "without_end": sum(note.expires_at is None for note in notes),
        },
    }
