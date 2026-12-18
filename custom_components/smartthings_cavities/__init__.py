"""Expose extra SmartThings components (e.g. cavity-02) that the core integration skips.

Uses its own SmartThings OAuth app, client and event subscription. It shares
nothing with the built-in SmartThings integration except, through the public
device registry, linking its devices to the appliance devices that one created.
"""

from __future__ import annotations

import asyncio
import contextlib
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
import logging
from typing import Any

from aiohttp import ClientError, ClientResponseError
from pysmartthings import (
    SmartThings,
    SmartThingsAuthenticationFailedError,
    SmartThingsConnectionError,
    SmartThingsForbiddenError,
    SmartThingsQuotaExceededError,
    SmartThingsSinkError,
)
from pysmartthings.models import HealthStatus

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_ACCESS_TOKEN,
    CONF_TOKEN,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
)
from homeassistant.core import Event, HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import (
    ImplementationUnavailableError,
    OAuth2Session,
    async_get_config_entry_implementation,
)
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CONF_LOCATION_ID,
    CONF_SUBSCRIPTION_ID,
    MAIN,
    TOKEN_CHECK_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


@dataclass
class CavityDevice:
    """A SmartThings device that has components besides main."""

    device: Any  # pysmartthings.Device
    status: dict[str, Any]  # component -> capability -> attribute -> Status
    online: bool


@dataclass
class CavitiesData:
    """Runtime data for a config entry."""

    client: SmartThings
    devices: dict[str, CavityDevice]
    subscription_task: asyncio.Task[None]


type CavitiesConfigEntry = ConfigEntry[CavitiesData]


async def async_setup_entry(hass: HomeAssistant, entry: CavitiesConfigEntry) -> bool:
    """Set up from a config entry."""
    if CONF_TOKEN not in entry.data:
        # 0.1.x entries borrowed the core SmartThings connection.
        raise ConfigEntryAuthFailed("Sign in to SmartThings to finish the upgrade")
    try:
        implementation = await async_get_config_entry_implementation(hass, entry)
    except (ValueError, ImplementationUnavailableError) as err:
        raise ConfigEntryAuthFailed("SmartThings credentials are missing") from err
    session = OAuth2Session(hass, entry, implementation)
    try:
        await session.async_ensure_token_valid()
    except ClientResponseError as err:
        if err.status in (HTTPStatus.BAD_REQUEST, HTTPStatus.UNAUTHORIZED):
            raise ConfigEntryAuthFailed("SmartThings token is no longer valid") from err
        raise ConfigEntryNotReady from err
    except ClientError as err:
        raise ConfigEntryNotReady from err

    client = SmartThings(session=async_get_clientsession(hass))

    async def _refresh_token() -> str:
        await session.async_ensure_token_valid()
        return str(session.token[CONF_ACCESS_TOKEN])

    client.refresh_token_function = _refresh_token

    async def _keep_token_valid(_: datetime) -> None:
        try:
            await session.async_ensure_token_valid()
        except (ClientError, TimeoutError) as err:
            _LOGGER.debug("Error refreshing the SmartThings token: %s", err)

    entry.async_on_unload(
        async_track_time_interval(hass, _keep_token_valid, TOKEN_CHECK_INTERVAL)
    )

    def _set_subscription_id(identifier: str | None) -> None:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_SUBSCRIPTION_ID: identifier}
        )

    client.new_subscription_id_callback = _set_subscription_id
    client.max_connections_reached_callback = lambda: (
        hass.config_entries.async_schedule_reload(entry.entry_id)
    )

    location_id = entry.data[CONF_LOCATION_ID]
    try:
        # A subscription left over from an unclean shutdown.
        if (old_id := entry.data.get(CONF_SUBSCRIPTION_ID)) is not None:
            await client.delete_subscription(old_id)
        subscription = await client.create_subscription(location_id)
        devices = await _async_fetch_devices(client, location_id)
    except SmartThingsAuthenticationFailedError as err:
        raise ConfigEntryAuthFailed from err
    except SmartThingsForbiddenError as err:
        raise ConfigEntryNotReady(
            "SmartThings refused the request; check your SmartThings API plan"
        ) from err
    except SmartThingsQuotaExceededError as err:
        raise ConfigEntryNotReady("SmartThings API quota exceeded") from err
    except (SmartThingsConnectionError, SmartThingsSinkError) as err:
        raise ConfigEntryNotReady from err
    _set_subscription_id(subscription.subscription_id)

    async def _subscribe() -> None:
        try:
            await client.subscribe(location_id, subscription)
        except (SmartThingsAuthenticationFailedError, SmartThingsForbiddenError):
            entry.async_start_reauth(hass)

    subscription_task = entry.async_create_background_task(
        hass, _subscribe(), f"{entry.domain}_event_stream"
    )
    entry.runtime_data = CavitiesData(
        client=client, devices=devices, subscription_task=subscription_task
    )

    async def _on_stop(_: Event) -> None:
        await _async_release_subscription(entry)

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _on_stop)
    )

    _LOGGER.debug(
        "Extra components found: %s",
        {
            dev.device.label: [c for c in dev.status if c != MAIN]
            for dev in devices.values()
        },
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_fetch_devices(
    client: SmartThings, location_id: str
) -> dict[str, CavityDevice]:
    """Fetch status for devices that have components besides main.

    Single-component devices are skipped without a status call, to save API quota.
    """
    devices: dict[str, CavityDevice] = {}
    for device in await client.get_devices(location_ids=[location_id]):
        if not any(component != MAIN for component in device.components):
            continue
        status = await client.get_device_status(device.device_id)
        health = await client.get_device_health(device.device_id)
        devices[device.device_id] = CavityDevice(
            device=device,
            status=status,
            online=health.state == HealthStatus.ONLINE,
        )
    return devices


async def _async_release_subscription(entry: CavitiesConfigEntry) -> None:
    """Stop the event stream and delete its subscription."""
    task = entry.runtime_data.subscription_task
    if not task.done():
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    if (subscription_id := entry.data.get(CONF_SUBSCRIPTION_ID)) is not None:
        with contextlib.suppress(
            SmartThingsAuthenticationFailedError,
            SmartThingsConnectionError,
            SmartThingsForbiddenError,
            SmartThingsQuotaExceededError,
        ):
            await entry.runtime_data.client.delete_subscription(subscription_id)


async def async_unload_entry(hass: HomeAssistant, entry: CavitiesConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await _async_release_subscription(entry)
    return unloaded
