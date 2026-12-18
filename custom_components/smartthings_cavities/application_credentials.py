"""Application credentials platform for SmartThings Extra Cavities."""

from base64 import b64encode
from typing import cast

from homeassistant.components.application_credentials import (
    AuthImplementation,
    AuthorizationServer,
    ClientCredential,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import AbstractOAuth2Implementation

from .const import SMARTTHINGS_API_URL, SMARTTHINGS_AUTH_URL


async def async_get_auth_implementation(
    hass: HomeAssistant, auth_domain: str, credential: ClientCredential
) -> AbstractOAuth2Implementation:
    """Return auth implementation."""
    return SmartThingsOAuth2Implementation(
        hass,
        auth_domain,
        credential,
        authorization_server=AuthorizationServer(
            authorize_url=f"{SMARTTHINGS_API_URL}/oauth/authorize",
            token_url=f"{SMARTTHINGS_AUTH_URL}/oauth/token",
        ),
    )


async def async_get_description_placeholders(hass: HomeAssistant) -> dict[str, str]:
    """Return description placeholders for the credentials dialog."""
    return {"redirect_url": "https://my.home-assistant.io/redirect/oauth"}


class SmartThingsOAuth2Implementation(AuthImplementation):
    """SmartThings wants the client credentials as HTTP basic auth."""

    async def _token_request(self, data: dict) -> dict:
        """Make a token request."""
        basic = b64encode(f"{self.client_id}:{self.client_secret}".encode()).decode()
        resp = await async_get_clientsession(self.hass).post(
            self.token_url,
            data=data,
            headers={"Authorization": f"Basic {basic}"},
        )
        resp.raise_for_status()
        return cast(dict, await resp.json())
