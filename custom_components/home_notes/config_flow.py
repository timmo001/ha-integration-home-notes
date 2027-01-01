"""Config flow for Home notes."""

from typing import Any, override

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN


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
