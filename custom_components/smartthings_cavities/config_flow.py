"""Config flow for SmartThings Extra Cavities."""

from collections.abc import Mapping
import logging
from typing import Any
from uuid import uuid4

import probatio
from pysmartthings import (
    SmartThings,
    SmartThingsAuthenticationFailedError,
    SmartThingsConnectionError,
    SmartThingsForbiddenError,
    SmartThingsQuotaExceededError,
)

from homeassistant.components.application_credentials import (
    ClientCredential,
    async_import_client_credential,
)
from homeassistant.config_entries import SOURCE_REAUTH, ConfigFlowResult
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_TOKEN
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import (
    AbstractOAuth2FlowHandler,
    ImplementationUnavailableError,
    async_get_implementations,
    async_get_redirect_uri,
)
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    APP_DISPLAY_NAME,
    APP_NAME_PREFIX,
    CONF_APP_ID,
    CONF_LOCATION_ID,
    CONF_PAT_TOKEN,
    DOMAIN,
    MANAGE_PLANS_URL,
    PAT_TOKEN_URL,
    SCOPES,
)


class CavitiesConfigFlow(AbstractOAuth2FlowHandler, domain=DOMAIN):
    """Sign in to SmartThings with this integration's own OAuth app."""

    VERSION = 1
    DOMAIN = DOMAIN

    def __init__(self) -> None:
        """Initialize the flow."""
        super().__init__()
        self._app_id: str | None = None

    @property
    def logger(self) -> logging.Logger:
        """Return logger."""
        return logging.getLogger(__name__)

    @property
    def extra_authorize_data(self) -> dict[str, Any]:
        """Request the read-only scopes."""
        return {"scope": " ".join(SCOPES)}

    async def async_step_pick_implementation(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Use stored application credentials, or create an app from a PAT."""
        try:
            implementations = await async_get_implementations(self.hass, DOMAIN)
        except ImplementationUnavailableError:
            implementations = {}
        if not implementations:
            return await self.async_step_pat()
        return await super().async_step_pick_implementation(user_input)

    async def async_step_pat(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Create an OAuth app in the user's SmartThings account from a PAT."""
        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                await self._async_create_app(user_input[CONF_PAT_TOKEN])
            except SmartThingsAuthenticationFailedError:
                errors["base"] = "invalid_pat"
            except SmartThingsForbiddenError:
                errors["base"] = "entitlement_required"
            except SmartThingsQuotaExceededError:
                errors["base"] = "quota_exceeded"
            except SmartThingsConnectionError:
                errors["base"] = "cannot_connect"
            else:
                return await self.async_step_auth()
        return self.async_show_form(
            step_id="pat",
            data_schema=probatio.Schema(
                {
                    probatio.Required(CONF_PAT_TOKEN): TextSelector(
                        TextSelectorConfig(type=TextSelectorType.PASSWORD)
                    )
                }
            ),
            errors=errors,
            description_placeholders={
                "token_url": PAT_TOKEN_URL,
                "manage_plans_url": MANAGE_PLANS_URL,
            },
        )

    async def _async_create_app(self, pat: str) -> None:
        """Create the app and store its client ID and secret."""
        client = SmartThings(session=async_get_clientsession(self.hass))
        client.authenticate(pat)
        app = await client.create_app(
            app_name=APP_NAME_PREFIX + str(uuid4()),
            display_name=APP_DISPLAY_NAME,
            description=self.hass.config.location_name,
            redirect_uris=[async_get_redirect_uri(self.hass)],
            scopes=SCOPES,
        )
        self._app_id = app.app_id
        auth_domain = f"{DOMAIN}_{app.app_id}"
        await async_import_client_credential(
            self.hass,
            DOMAIN,
            ClientCredential(app.client_id, app.client_secret, name=APP_DISPLAY_NAME),
            auth_domain=auth_domain,
        )
        implementations = await async_get_implementations(self.hass, DOMAIN)
        self.flow_impl = implementations[auth_domain]

    async def async_oauth_create_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Create the entry for the first SmartThings location."""
        if not set(data[CONF_TOKEN]["scope"].split()) >= set(SCOPES):
            return self.async_abort(reason="missing_scopes")
        client = SmartThings(session=async_get_clientsession(self.hass))
        client.authenticate(data[CONF_TOKEN][CONF_ACCESS_TOKEN])
        try:
            locations = await client.get_locations()
        except SmartThingsQuotaExceededError:
            return self.async_abort(
                reason="quota_exceeded",
                description_placeholders={"manage_plans_url": MANAGE_PLANS_URL},
            )
        except SmartThingsForbiddenError:
            return self.async_abort(reason="entitlement_required")
        except SmartThingsConnectionError:
            return self.async_abort(reason="cannot_connect")
        if not locations:
            return self.async_abort(reason="no_locations")
        location = locations[0]
        await self.async_set_unique_id(location.location_id)
        entry_data = {**data, CONF_LOCATION_ID: location.location_id}
        if self._app_id is not None:
            entry_data[CONF_APP_ID] = self._app_id

        if self.source == SOURCE_REAUTH:
            entry = self._get_reauth_entry()
            # Entries from 0.1.x borrowed the core connection and have no unique ID.
            if entry.unique_id is not None:
                self._abort_if_unique_id_mismatch(reason="wrong_account")
            return self.async_update_reload_and_abort(
                entry, data_updates=entry_data, unique_id=location.location_id
            )
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=location.name, data=entry_data)

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Handle an expired or revoked token."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm reauth."""
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm")
        return await self.async_step_user()
