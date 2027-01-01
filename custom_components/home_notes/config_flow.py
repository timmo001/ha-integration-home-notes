"""Config and options flow for Home notes."""

from typing import Any, Final, override

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
)
import probatio

from . import HomeNotesConfigEntry
from .const import (
    CONF_DONE_HOURS,
    CONF_MAX_NOTES,
    CONF_MESSAGE_DAYS,
    CONF_RESTRICT_CHANGES,
    CONF_UNTOUCHED_DAYS,
    DEFAULT_OPTIONS,
    DOMAIN,
)

# The lowest and the highest number each option takes. The selectors leave them
# out: their own error doesn't say the range
RANGES: Final = {
    CONF_MAX_NOTES: (10, 1000),
    CONF_DONE_HOURS: (1, 720),
    CONF_MESSAGE_DAYS: (1, 365),
    CONF_UNTOUCHED_DAYS: (1, 365),
}


def _whole_number(unit: str | None = None) -> probatio.All[Any]:
    """Return a field for a whole number."""
    config = NumberSelectorConfig(step=1, mode=NumberSelectorMode.BOX)
    if unit:
        config["unit_of_measurement"] = unit
    return probatio.All(NumberSelector(config), probatio.Coerce(int))


OPTIONS_SCHEMA: Final = probatio.Schema(
    {
        probatio.Required(CONF_MAX_NOTES): _whole_number(),
        probatio.Required(CONF_DONE_HOURS): _whole_number(UnitOfTime.HOURS),
        probatio.Required(CONF_MESSAGE_DAYS): _whole_number(UnitOfTime.DAYS),
        probatio.Required(CONF_UNTOUCHED_DAYS): _whole_number(UnitOfTime.DAYS),
        probatio.Required(CONF_RESTRICT_CHANGES): BooleanSelector(),
    }
)


class HomeNotesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Home notes."""

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask to add the board."""
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="Home notes", data={})

    @staticmethod
    @callback
    @override
    def async_get_options_flow(
        config_entry: HomeNotesConfigEntry,
    ) -> HomeNotesOptionsFlow:
        """Return the options flow."""
        return HomeNotesOptionsFlow()


class HomeNotesOptionsFlow(OptionsFlowWithReload):
    """Handle the options of Home notes."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the limits and who may change what."""
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = {
                field: f"{field}_range"
                for field, (low, high) in RANGES.items()
                if not low <= user_input[field] <= high
            }
            if not errors:
                return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA,
                user_input or {**DEFAULT_OPTIONS, **self.config_entry.options},
            ),
            errors=errors,
            description_placeholders={
                f"{field}_{end}": f"{number:,}"
                for field, numbers in RANGES.items()
                for end, number in zip(("low", "high"), numbers, strict=True)
            },
        )
