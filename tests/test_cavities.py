"""Simulate the Kitchen Oven (main + cavity-02 + cavity-03) and check entities."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from pysmartthings.models import Status

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry

DEV = "dev-oven"


def st(v):
    return Status(value=v, unit=None, data=None)


def oven_status():
    op = lambda: {
        "machineState": st("ready"),
        "ovenJobState": st("ready"),
        "completionTime": st("2026-12-12T02:00:45.530Z"),
    }
    return {
        "main": {
            "samsungce.doorState": {"doorState": st("closed")},
            "ovenOperatingState": op(),
            "custom.disabledCapabilities": {"disabledCapabilities": st([])},
        },
        "cavity-02": {
            "custom.disabledCapabilities": {"disabledCapabilities": st([])},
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


async def test_entities_and_events(hass: HomeAssistant, enable_custom_integrations) -> None:
    listeners = {}

    client = MagicMock()

    def add_cap(device_id, component, capability, cb):
        listeners.setdefault((component, str(capability)), []).append(cb)
        return lambda: None

    client.add_device_capability_event_listener.side_effect = add_cap
    client.add_device_availability_event_listener.return_value = lambda: None

    device = SimpleNamespace(
        device=SimpleNamespace(device_id=DEV, label="Kitchen Oven"),
        status=oven_status(),
        online=True,
    )

    # Fake a loaded core SmartThings entry + its device in the registry.
    st_entry = MockConfigEntry(domain="smartthings", data={}, state=ConfigEntryState.LOADED)
    st_entry.add_to_hass(hass)
    st_entry.runtime_data = SimpleNamespace(client=client, devices={DEV: device})
    from homeassistant.helpers import device_registry as dr

    dr.async_get(hass).async_get_or_create(
        config_entry_id=st_entry.entry_id,
        identifiers={("smartthings", DEV)},
        name="Kitchen Oven",
    )
    hass.config.components.add("smartthings")

    entry = MockConfigEntry(domain="smartthings_cavities", data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    states = {s.entity_id: s.state for s in hass.states.async_all()}

    door = "binary_sensor.kitchen_oven_cavity_2_door"
    assert states[door] == "off"
    assert hass.states.get(door).attributes["device_class"] == "door"
    assert states["binary_sensor.kitchen_oven_cavity_3_divider"] == "off"
    assert states["sensor.kitchen_oven_cavity_2_machine_state"] == "ready"
    assert states["sensor.kitchen_oven_cavity_2_mode"] == "NoOperation"
    assert states["sensor.kitchen_oven_cavity_2_completion_time"].startswith("2026-12-12T02:00:45")
    # main is left to the core integration
    assert not any("main" in k for k in states)
    # Entities attach to the existing SmartThings device
    from homeassistant.helpers import entity_registry as er
    ent = er.async_get(hass).async_get(door)
    cav = dr.async_get(hass).async_get(ent.device_id)
    assert cav.name == "Kitchen Oven Cavity 2"
    parent = dr.async_get(hass).async_get_device_by_identifier(("smartthings", DEV), st_entry.entry_id)
    assert cav.via_device_id == parent.id

    # Push event: lower door opens
    for cb in listeners[("cavity-02", "samsungce.doorState")]:
        cb(SimpleNamespace(attribute="doorState", value="open"))
    await hass.async_block_till_done()
    assert hass.states.get(door).state == "on"

    # SmartThings reloads -> we reload too
    st_entry.mock_state(hass, ConfigEntryState.NOT_LOADED)
    st_entry._async_process_on_state_change()
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
