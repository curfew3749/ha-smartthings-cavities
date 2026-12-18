"""Config flow: create an OAuth app from a PAT, then sign in."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pysmartthings import SmartThingsForbiddenError

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import config_entry_oauth2_flow
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "smartthings_cavities"
TOKEN_URL = "https://auth-global.api.smartthings.com/oauth/token"


@pytest.fixture
def client() -> MagicMock:
    client = MagicMock()
    client.create_app = AsyncMock(
        return_value=SimpleNamespace(app_id="app-1", client_id="cid", client_secret="sec")
    )
    client.get_locations = AsyncMock(
        return_value=[SimpleNamespace(location_id="loc-1", name="Home")]
    )
    return client


@pytest.mark.usefixtures("current_request_with_host")
async def test_pat_then_oauth(
    hass: HomeAssistant,
    enable_custom_integrations,
    hass_client_no_auth,
    aioclient_mock,
    client: MagicMock,
) -> None:
    assert await async_setup_component(hass, "application_credentials", {})
    with patch(f"custom_components.{DOMAIN}.config_flow.SmartThings", return_value=client):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["step_id"] == "pat"

        client.create_app.side_effect = SmartThingsForbiddenError("no plan")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"pat_token": "pat"}
        )
        assert result["errors"] == {"base": "entitlement_required"}

        client.create_app.side_effect = None
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"pat_token": "pat"}
        )
        assert result["type"] is FlowResultType.EXTERNAL_STEP
        assert "client_id=cid" in result["url"]
        assert "scope=r:devices:*+r:locations:*+sse" in result["url"]
        assert client.create_app.await_args.kwargs["scopes"] == [
            "r:devices:*",
            "r:locations:*",
            "sse",
        ]

        state = config_entry_oauth2_flow._encode_jwt(
            hass,
            {
                "flow_id": result["flow_id"],
                "redirect_uri": "https://example.com/auth/external/callback",
            },
        )
        http = await hass_client_no_auth()
        resp = await http.get(f"/auth/external/callback?code=abcd&state={state}")
        assert resp.status == 200
        aioclient_mock.post(
            TOKEN_URL,
            json={
                "access_token": "tok",
                "refresh_token": "ref",
                "expires_in": 3600,
                "token_type": "Bearer",
                "scope": "r:devices:* r:locations:* sse",
            },
        )
        with patch(f"custom_components.{DOMAIN}.async_setup_entry", return_value=True):
            result = await hass.config_entries.flow.async_configure(result["flow_id"])

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Home"
    assert result["result"].unique_id == "loc-1"
    assert result["data"]["app_id"] == "app-1"
    assert result["data"]["location_id"] == "loc-1"
    assert result["data"]["auth_implementation"] == f"{DOMAIN}_app-1"


@pytest.mark.usefixtures("current_request_with_host")
async def test_upgrade_from_borrowed_connection(
    hass: HomeAssistant,
    enable_custom_integrations,
    hass_client_no_auth,
    aioclient_mock,
    client: MagicMock,
) -> None:
    """A 0.1.x entry (no token, no unique ID) signs in through reauth."""

    assert await async_setup_component(hass, "application_credentials", {})
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    with patch(f"custom_components.{DOMAIN}.config_flow.SmartThings", return_value=client):
        result = await entry.start_reauth_flow(hass)
        assert result["step_id"] == "reauth_confirm"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["step_id"] == "pat"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"pat_token": "pat"}
        )
        state = config_entry_oauth2_flow._encode_jwt(
            hass,
            {
                "flow_id": result["flow_id"],
                "redirect_uri": "https://example.com/auth/external/callback",
            },
        )
        http = await hass_client_no_auth()
        await http.get(f"/auth/external/callback?code=abcd&state={state}")
        aioclient_mock.post(
            TOKEN_URL,
            json={
                "access_token": "tok",
                "refresh_token": "ref",
                "expires_in": 3600,
                "token_type": "Bearer",
                "scope": "r:devices:* r:locations:* sse",
            },
        )
        with patch(f"custom_components.{DOMAIN}.async_setup_entry", return_value=True):
            result = await hass.config_entries.flow.async_configure(result["flow_id"])

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.unique_id == "loc-1"
    assert entry.data["token"]["access_token"] == "tok"
    assert entry.data["location_id"] == "loc-1"
