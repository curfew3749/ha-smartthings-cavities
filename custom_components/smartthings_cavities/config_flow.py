"""Config flow for SmartThings Extra Cavities."""

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN, SMARTTHINGS_DOMAIN


class CavitiesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Single-step flow: nothing to configure."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm and create the entry."""
        if not self.hass.config_entries.async_entries(SMARTTHINGS_DOMAIN):
            return self.async_abort(reason="no_smartthings")
        if user_input is not None:
            return self.async_create_entry(title="SmartThings Extra Cavities", data={})
        return self.async_show_form(step_id="user")
