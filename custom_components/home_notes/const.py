"""Constants for Home notes."""

from datetime import timedelta
from enum import StrEnum
from typing import Final

DOMAIN: Final = "home_notes"

CONF_DONE_HOURS: Final = "done_hours"
CONF_MAX_NOTES: Final = "max_notes"
CONF_MESSAGE_DAYS: Final = "message_days"
CONF_RESTRICT_CHANGES: Final = "restrict_changes"
CONF_UNTOUCHED_DAYS: Final = "untouched_days"

DEFAULT_OPTIONS: Final[dict[str, int | bool]] = {
    CONF_MAX_NOTES: 200,
    CONF_DONE_HOURS: 12,
    CONF_MESSAGE_DAYS: 1,
    CONF_UNTOUCHED_DAYS: 30,
    CONF_RESTRICT_CHANGES: False,
}

SAVE_DELAY: Final = timedelta(seconds=2)


class NoteField(StrEnum):
    """The fields a sender may set."""

    TYPE = "type"
    LEVEL = "level"
    STATUS = "status"
    TITLE = "title"
    MESSAGE = "message"
    TAG = "tag"
    CATEGORY = "category"
    SOURCE = "source"
    EXPIRES_AT = "expires_at"
    EXPIRES_IN = "expires_in"
    LINK = "link"
    LINK_LABEL = "link_label"
    PROGRESS = "progress"
    PROGRESS_MAX = "progress_max"
    ENDS_AT = "ends_at"
    ICON = "icon"
    COLOR = "color"
    LOOK = "look"


class NoteType(StrEnum):
    """What a note is for."""

    ALERT = "alert"
    PROGRESS = "progress"
    MESSAGE = "message"


class NoteLevel(StrEnum):
    """What a note means."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"
    SUCCESS = "success"


class NoteStatus(StrEnum):
    """Where a note is in its life."""

    OPEN = "open"
    KNOWN = "known"
    DONE = "done"


class NoteEvent(StrEnum):
    """What happened to a note."""

    ADDED = "added"
    UPDATED = "updated"
    KNOWN = "known"
    DONE = "done"
    REOPENED = "reopened"
    REMOVED = "removed"
    EXPIRED = "expired"
