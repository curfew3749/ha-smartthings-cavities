"""Sensors for extra SmartThings components."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import CavitiesConfigEntry
from .entity import CavityDescription, CavityEntity, iter_matches


@dataclass(frozen=True, kw_only=True)
class CavitySensorDescription(CavityDescription, SensorEntityDescription):
    """Sensor description."""


DESCRIPTIONS = (
    CavitySensorDescription(
        key="machine_state",
        capability="ovenOperatingState",
        attribute="machineState",
        label="machine state",
    ),
    CavitySensorDescription(
        key="job_state",
        capability="ovenOperatingState",
        attribute="ovenJobState",
        label="job state",
    ),
    CavitySensorDescription(
        key="completion_time",
        capability="ovenOperatingState",
        attribute="completionTime",
        label="completion time",
        device_class=SensorDeviceClass.TIMESTAMP,
    ),
    CavitySensorDescription(
        key="mode",
        capability="samsungce.ovenMode",
        attribute="ovenMode",
        label="mode",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CavitiesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add sensors."""
    async_add_entities(
        CavitySensor(*match)
        for match in iter_matches(hass, entry.runtime_data, DESCRIPTIONS)
    )


class CavitySensor(CavityEntity, SensorEntity):
    """Sensor for an extra component."""

    entity_description: CavitySensorDescription

    @property
    def native_value(self) -> str | datetime | None:
        """Return the state."""
        if self._value is None:
            return None
        if self.entity_description.device_class is SensorDeviceClass.TIMESTAMP:
            return dt_util.parse_datetime(str(self._value))
        return str(self._value)
