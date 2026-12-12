"""Expose extra SmartThings components (e.g. cavity-02) that the core integration skips.

Piggybacks on the loaded core SmartThings config entry: reuses its client and
its live event subscription, so no extra login or polling is needed.
"""

from __future__ import annotations

from dataclasses import dataclass
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady

from .const import MAIN, SMARTTHINGS_DOMAIN

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


@dataclass
class Source:
    """One loaded core SmartThings entry we read from."""

    client: Any  # pysmartthings.SmartThings
    devices: dict[str, Any]  # device_id -> core FullDevice
    entry_id: str  # the core SmartThings config entry


type CavitiesConfigEntry = ConfigEntry[list[Source]]


async def async_setup_entry(hass: HomeAssistant, entry: CavitiesConfigEntry) -> bool:
    """Set up from a config entry."""
    st_entries = hass.config_entries.async_entries(SMARTTHINGS_DOMAIN)
    loaded = [e for e in st_entries if e.state is ConfigEntryState.LOADED]
    if not loaded:
        raise ConfigEntryNotReady("SmartThings integration is not loaded yet")

    entry.runtime_data = [
        Source(
            client=e.runtime_data.client,
            devices=e.runtime_data.devices,
            entry_id=e.entry_id,
        )
        for e in loaded
    ]

    # If SmartThings unloads or reloads, its client is replaced and our listeners
    # go dead. Reload ourselves; setup retries until SmartThings is back.
    @callback
    def _st_state_changed() -> None:
        if any(e.state is not ConfigEntryState.LOADED for e in st_entries):
            hass.config_entries.async_schedule_reload(entry.entry_id)

    for st_entry in st_entries:
        entry.async_on_unload(st_entry.async_on_state_change(_st_state_changed))

    _LOGGER.debug(
        "Extra components found: %s",
        {
            dev.device.label: [c for c in dev.status if c != MAIN]
            for src in entry.runtime_data
            for dev in src.devices.values()
            if len(dev.status) > 1
        },
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CavitiesConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
