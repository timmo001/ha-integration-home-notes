"""A note, and the checks on what a sender asks for."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields
from datetime import datetime, timedelta
from enum import StrEnum
from math import isfinite
import re
from typing import Any, Final, Self, TypedDict

from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util
import probatio

from .const import DOMAIN, NoteField, NoteLevel, NoteStatus, NoteType

NEVER: Final = "never"

TEXT_LIMITS: Final = {
    NoteField.TITLE: 120,
    NoteField.MESSAGE: 2000,
    NoteField.TAG: 64,
    NoteField.SOURCE: 64,
    NoteField.LINK_LABEL: 24,
}

OPTIONS: Final[dict[str, type[StrEnum]]] = {
    NoteField.TYPE: NoteType,
    NoteField.LEVEL: NoteLevel,
    NoteField.STATUS: NoteStatus,
}

# The names the frontend turns into a theme's color
COLORS: Final = frozenset(
    {
        "primary",
        "accent",
        "red",
        "pink",
        "purple",
        "deep-purple",
        "indigo",
        "blue",
        "light-blue",
        "cyan",
        "teal",
        "green",
        "light-green",
        "lime",
        "yellow",
        "amber",
        "orange",
        "deep-orange",
        "brown",
        "light-grey",
        "grey",
        "dark-grey",
        "blue-grey",
        "black",
        "white",
        "primary-text",
        "secondary-text",
        "disabled",
    }
)

CATEGORY_PATTERN: Final = re.compile(r"[a-z0-9_]{1,32}")
HEX_COLOR_PATTERN: Final = re.compile(r"#[0-9a-fA-F]{6}")
ICON_PATTERN: Final = re.compile(r"[a-zA-Z0-9_-]+:[a-zA-Z0-9_-]+")
# Browsers drop tabs and line breaks from an address, so "/<tab>/host" would
# leave Home Assistant. Spaces and control characters are refused anywhere
# An @ before the path means there's a name or a password in it
LINK_PATTERN: Final = re.compile(
    r"(?:/(?![/\\])|https?://(?![^/\\?#]*@)[^\s\x00-\x1f\x7f/\\?#])"
    r"[^\s\x00-\x1f\x7f]*",
    re.IGNORECASE,
)
LINK_LIMIT: Final = 2000
ICON_LIMIT: Final = 64


class Sender(TypedDict):
    """The person who sent a note."""

    user_id: str
    name: str


@dataclass(frozen=True, kw_only=True, slots=True)
class Note:
    """A note on the board."""

    note_id: str
    type: NoteType = NoteType.ALERT
    level: NoteLevel = NoteLevel.INFO
    status: NoteStatus = NoteStatus.OPEN
    title: str | None = None
    message: str | None = None
    tag: str | None = None
    category: str | None = None
    sender: Sender | None = None
    source: str | None = None
    created: datetime
    updated: datetime
    done_at: datetime | None = None
    expires_at: datetime | None = None
    link: str | None = None
    link_label: str | None = None
    progress: float | None = None
    progress_max: float | None = None
    ends_at: datetime | None = None
    icon: str | None = None
    color: str | None = None
    look: dict[str, Any] | None = None
    # Only the store has these three. An end that was filled in from the options,
    # when the same note was last sent again without a change, and the most serious
    # a known note has been since it was made known
    default_end: bool = False
    touched: datetime | None = None
    known_level: NoteLevel | None = None

    def as_stored(self) -> dict[str, Any]:
        """Return the note as the store keeps it."""
        return {field.name: _plain(getattr(self, field.name)) for field in fields(self)}

    def as_dict(self) -> dict[str, Any]:
        """Return the note as the card and the actions show it."""
        data = self.as_stored()
        del data["default_end"], data["touched"], data["known_level"]
        return data

    @classmethod
    def from_stored(cls, data: Mapping[str, Any]) -> Self:
        """Return a note from the store, without what only a newer version knows."""
        names = {field.name for field in fields(cls)}
        known_level = data["known_level"]
        return cls(
            **{
                **{key: value for key, value in data.items() if key in names},
                "known_level": NoteLevel(known_level) if known_level else None,
                "type": NoteType(data["type"]),
                "level": NoteLevel(data["level"]),
                "status": NoteStatus(data["status"]),
                "created": datetime.fromisoformat(data["created"]),
                "updated": datetime.fromisoformat(data["updated"]),
                **{
                    key: datetime.fromisoformat(data[key]) if data[key] else None
                    for key in ("done_at", "expires_at", "ends_at", "touched")
                },
            }
        )


def _plain(value: Any) -> Any:
    """Return a value as JSON has it."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, StrEnum):
        return value.value
    return value


def invalid(key: str, **placeholders: str) -> ServiceValidationError:
    """Return a translated error about what a sender asked for."""
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders,
    )


def is_empty(value: Any) -> bool:
    """Return if a field is given without a value."""
    return value is None or (isinstance(value, str) and not value.strip())


def clean_fields(data: Mapping[str, Any]) -> dict[str, Any]:
    """Check the fields a sender gave, and return them as a note keeps them.

    An empty one becomes None. Instead of `expires_in` there's an `expires_at`,
    which is None for no end.
    """
    cleaned = {
        str(field): None
        if is_empty(value)
        else _CLEANERS[NoteField(field)](field, value)
        for field, value in data.items()
    }
    if NoteField.EXPIRES_IN in cleaned:
        expires_in = cleaned.pop(NoteField.EXPIRES_IN)
        if expires_in and cleaned.get(NoteField.EXPIRES_AT):
            raise invalid("two_ends")
        cleaned[NoteField.EXPIRES_AT] = expires_in or cleaned.get(NoteField.EXPIRES_AT)
    expires_at = cleaned.get(NoteField.EXPIRES_AT)
    if expires_at == NEVER:
        cleaned[NoteField.EXPIRES_AT] = None
    elif expires_at is not None and expires_at <= dt_util.utcnow():
        raise invalid("end_in_past")
    return cleaned


def clean_filter(field: str, value: Any) -> list[Any]:
    """Check what notes are picked by: one value or a list. Empty means all."""
    clean = _CLEANERS[NoteField(field)]
    return [clean(field, item) for item in cv.ensure_list(value) if not is_empty(item)]


def _option(field: str, value: Any) -> StrEnum:
    """Return one of a field's options."""
    options = OPTIONS[field]
    try:
        return options(value)
    except ValueError as err:
        raise invalid(
            "unknown_option", field=field, options=", ".join(options)
        ) from err


def _text(field: str, value: Any) -> str:
    """Return plain text within the field's limit."""
    if not isinstance(value, str | int | float):
        raise invalid("invalid_text", field=field)
    text = str(value).strip()
    if field != NoteField.MESSAGE:
        # One line
        text = " ".join(text.split())
    _check_length(field, text, TEXT_LIMITS[NoteField(field)])
    return text


def _check_length(field: str, text: str, limit: int) -> None:
    """Refuse a text that's too long."""
    if len(text) > limit:
        raise invalid("too_long", field=field, limit=f"{limit:,}")


def _pattern(
    pattern: re.Pattern[str], key: str, limit: int | None = None
) -> Callable[[str, Any], str]:
    """Return a check that a text fits a pattern."""

    def check(field: str, value: Any) -> str:
        if not isinstance(value, str) or not pattern.fullmatch(value):
            raise invalid(key)
        if limit:
            _check_length(field, value, limit)
        return value

    return check


def _color(_field: str, value: Any) -> str:
    """Return a theme color's name or a hex color."""
    if isinstance(value, str) and (
        value in COLORS or HEX_COLOR_PATTERN.fullmatch(value)
    ):
        return value
    raise invalid("invalid_color")


def _number(field: str, value: Any) -> float:
    """Return a number that isn't negative, whole where it can be."""
    try:
        number = float(value)
    except (TypeError, ValueError) as err:
        raise invalid("invalid_number", field=field) from err
    if (
        not isfinite(number)
        or number < 0
        or (field == NoteField.PROGRESS_MAX and number == 0)
    ):
        raise invalid("invalid_number", field=field)
    return int(number) if number.is_integer() else number


def _time(field: str, value: Any) -> datetime:
    """Return a time in UTC. One without a time zone is in the home's."""
    # A date without a time is the end of that day. YAML gives it as a date
    if day := dt_util.parse_date(str(value).strip()):
        value = f"{day} 23:59:59"
    try:
        return dt_util.as_utc(cv.datetime(value))
    except (probatio.Invalid, OverflowError) as err:
        raise invalid("invalid_time", field=field) from err


def _expires_at(field: str, value: Any) -> datetime | str:
    """Return when a note ends, or that it never does."""
    return NEVER if value == NEVER else _time(field, value)


def _expires_in(field: str, value: Any) -> datetime:
    """Return when a note ends that stays for a while."""
    try:
        duration: timedelta = cv.time_period(value)
        return dt_util.utcnow() + duration
    except (probatio.Invalid, OverflowError) as err:
        raise invalid("invalid_duration", field=field) from err


def _one_of(*values: str) -> Callable[[Any], bool]:
    return lambda value: isinstance(value, str) and value in values


def _is_bool(value: Any) -> bool:
    return isinstance(value, bool)


def _is_look_icon(value: Any) -> bool:
    return isinstance(value, str) and (
        value in ("auto", "none")
        or (len(value) <= ICON_LIMIT and bool(ICON_PATTERN.fullmatch(value)))
    )


def _is_look_color(value: Any) -> bool:
    return isinstance(value, str) and (
        value == "auto" or value in COLORS or bool(HEX_COLOR_PATTERN.fullmatch(value))
    )


def _is_text_lines(value: Any) -> bool:
    return value == "all" or (type(value) is int and 0 <= value <= 10)


LOOK: Final[dict[str, Callable[[Any], bool]]] = {
    "icon": _is_look_icon,
    "color": _is_look_color,
    "box": _one_of("filled", "outlined", "plain"),
    "title": _is_bool,
    "text_lines": _is_text_lines,
    "time": _one_of("auto", "hidden", "relative", "clock"),
    "sender": _one_of("auto", "hidden", "name", "picture"),
    "progress": _one_of("bar", "blocks"),
    "percentage": _is_bool,
    "finish_time": _is_bool,
    "time_left": _is_bool,
    "link": _one_of("link", "button", "hidden"),
}


def _look(_field: str, value: Any) -> dict[str, Any] | None:
    """Return a note's own look."""
    if not isinstance(value, dict):
        raise invalid("look_without_settings", keys=", ".join(LOOK))
    for key, setting in value.items():
        if key not in LOOK or not LOOK[key](setting):
            raise invalid("invalid_look", setting=str(key), keys=", ".join(LOOK))
    return dict(value) or None


_CLEANERS: Final[dict[NoteField, Callable[[str, Any], Any]]] = {
    **dict.fromkeys((NoteField.TYPE, NoteField.LEVEL, NoteField.STATUS), _option),
    **dict.fromkeys(TEXT_LIMITS, _text),
    **dict.fromkeys((NoteField.PROGRESS, NoteField.PROGRESS_MAX), _number),
    NoteField.CATEGORY: _pattern(CATEGORY_PATTERN, "invalid_category"),
    NoteField.EXPIRES_AT: _expires_at,
    NoteField.EXPIRES_IN: _expires_in,
    NoteField.ENDS_AT: _time,
    NoteField.LINK: _pattern(LINK_PATTERN, "invalid_link", LINK_LIMIT),
    NoteField.ICON: _pattern(ICON_PATTERN, "invalid_icon", ICON_LIMIT),
    NoteField.COLOR: _color,
    NoteField.LOOK: _look,
}
