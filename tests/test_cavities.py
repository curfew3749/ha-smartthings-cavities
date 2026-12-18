"""Simulate the Kitchen Oven (main + cavity-02 + cavity-03) and check entities."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pysmartthings.models import HealthStatus
from pysmartthings.models import Status

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

DOMAIN = "smartthings_cavities"
DEV = "dev-oven"
LOCATION = "loc-1"
DOOR = "binary_sensor.kitchen_oven_cavity_2_door"


def st(v):
    return Status(value=v, unit=None, data=None)


def oven_status():
    def op():
        return {
            "machineState": st("ready"),
            "ovenJobState": st("ready"),
            "completionTime": st("2026-12-12T02:00:45.530Z"),
        }

    return {
        "main": {
            "samsungce.doorState": {"doorState": st("closed")},
            "ovenOperatingState": op(),
        },
        "cavity-02": {
            "samsungce.doorState": {"doorState": st("closed")},
            "ovenOperatingState": op(),
            "samsungce.ovenMode": {"ovenMode": st("NoOperation")},
        },
        "cavity-03": {
            "custom.disabledCapabilities": {"disabledCapabilities": st([])},
            "custom.ovenCavityStatus": {"ovenCavityStatus": st("off")},
            "ovenOperatingState": op(),
        },
    }


@pytest.fixture
def client() -> MagicMock:
    """A fake pysmartthings client with one oven and one single-component lamp."""
    client = MagicMock()
    client.listeners = {}

    def add_cap(device_id, component, capability, cb):
        client.listeners.setdefault((component, str(capability)), []).append(cb)
        return lambda: None

    client.add_device_capability_event_listener.side_effect = add_cap
    client.add_device_availability_event_listener.return_value = lambda: None
    oven = SimpleNamespace(
        device_id=DEV,
        label="Kitchen Oven",
        components={"main": None, "cavity-02": None, "cavity-03": None},
    )
    lamp = SimpleNamespace(device_id="dev-lamp", label="Lamp", components={"main": None})
    client.get_devices = AsyncMock(return_value=[oven, lamp])
    client.get_device_status = AsyncMock(return_value=oven_status())
    client.get_device_health = AsyncMock(
        return_value=SimpleNamespace(state=HealthStatus.ONLINE)
    )
    client.create_subscription = AsyncMock(
        return_value=SimpleNamespace(subscription_id="sub-1", registration_url="x")
    )
    client.delete_subscription = AsyncMock()
    client.subscribe = AsyncMock()
    return client


def token_entry(**data) -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id=LOCATION,
        data={
            "auth_implementation": DOMAIN,
            "token": {"access_token": "tok", "expires_at": 9e9, "scope": "sse"},
            "location_id": LOCATION,
            **data,
        },
    )


async def setup(hass: HomeAssistant, entry: MockConfigEntry, client: MagicMock) -> None:
    session = MagicMock(async_ensure_token_valid=AsyncMock(), token={"access_token": "tok"})
    with (
        patch(f"custom_components.{DOMAIN}.SmartThings", return_value=client),
        patch(f"custom_components.{DOMAIN}.async_get_config_entry_implementation"),
        patch(f"custom_components.{DOMAIN}.OAuth2Session", return_value=session),
    ):
        entry.add_to_hass(hass)
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


async def test_entities_and_events(
    hass: HomeAssistant, enable_custom_integrations, client: MagicMock
) -> None:
    # The appliance device the built-in integration made, as any integration could.
    core_entry = MockConfigEntry(domain="smartthings")
    core_entry.add_to_hass(hass)
    parent = dr.async_get(hass).async_get_or_create(
        config_entry_id=core_entry.entry_id,
        identifiers={("smartthings", DEV)},
        name="Kitchen Oven",
    )

    entry = token_entry(subscription_id="stale")
    await setup(hass, entry, client)
    assert entry.state is ConfigEntryState.LOADED

    client.delete_subscription.assert_awaited_once_with("stale")
    client.create_subscription.assert_awaited_once_with(LOCATION)
    client.subscribe.assert_awaited_once()
    assert entry.data["subscription_id"] == "sub-1"
    # Single-component devices cost no status call.
    client.get_device_status.assert_awaited_once_with(DEV)

    states = {s.entity_id: s.state for s in hass.states.async_all()}
    assert states[DOOR] == "off"
    assert hass.states.get(DOOR).attributes["device_class"] == "door"
    assert states["binary_sensor.kitchen_oven_cavity_3_divider"] == "off"
    assert states["sensor.kitchen_oven_cavity_2_machine_state"] == "ready"
    assert states["sensor.kitchen_oven_cavity_2_mode"] == "NoOperation"
    assert states["sensor.kitchen_oven_cavity_2_completion_time"].startswith(
        "2026-12-12T02:00:45"
    )
    assert not any("main" in k for k in states)

    cav = dr.async_get(hass).async_get(er.async_get(hass).async_get(DOOR).device_id)
    assert cav.name == "Kitchen Oven Cavity 2"
    assert cav.via_device_id == parent.id

    for cb in client.listeners[("cavity-02", "samsungce.doorState")]:
        cb(SimpleNamespace(attribute="doorState", value="open"))
    await hass.async_block_till_done()
    assert hass.states.get(DOOR).state == "on"

    client.delete_subscription.reset_mock()
    assert await hass.config_entries.async_unload(entry.entry_id)
    client.delete_subscription.assert_awaited_once_with("sub-1")


async def test_works_without_core_smartthings(
    hass: HomeAssistant, enable_custom_integrations, client: MagicMock
) -> None:
    entry = token_entry()
    await setup(hass, entry, client)
    assert entry.state is ConfigEntryState.LOADED
    cav = dr.async_get(hass).async_get(er.async_get(hass).async_get(DOOR).device_id)
    assert cav.via_device_id is None


async def test_old_entry_asks_to_sign_in(
    hass: HomeAssistant, enable_custom_integrations, client: MagicMock
) -> None:
    """0.1.x entries borrowed the core connection, so they need a sign-in."""
    entry = MockConfigEntry(domain=DOMAIN, data={})
    await setup(hass, entry, client)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [f["context"]["source"] for f in flows] == ["reauth"]
