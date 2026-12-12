"""Binary sensors for extra SmartThings components."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import CavitiesConfigEntry
from .entity import CavityDescription, CavityEntity, iter_matches


@dataclass(frozen=True, kw_only=True)
class CavityBinaryDescription(CavityDescription, BinarySensorEntityDescription):
    """Binary sensor description."""

    on_value: str


DESCRIPTIONS = (
    CavityBinaryDescription(
        key="door",
        capability="samsungce.doorState",
        attribute="doorState",
        label="door",
        device_class=BinarySensorDeviceClass.DOOR,
        on_value="open",
    ),
    CavityBinaryDescription(
        # On Samsung Flex Duo ovens this reports whether the divider is inserted.
        key="cavity_status",
        capability="custom.ovenCavityStatus",
        attribute="ovenCavityStatus",
        label="divider",
        on_value="on",
        skip_components=("cavity-01",),  # core already handles this one
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CavitiesConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add binary sensors."""
    async_add_entities(
        CavityBinarySensor(*match)
        for match in iter_matches(hass, entry.runtime_data, DESCRIPTIONS)
    )


class CavityBinarySensor(CavityEntity, BinarySensorEntity):
    """Binary sensor for an extra component."""

    entity_description: CavityBinaryDescription

    @property
    def is_on(self) -> bool | None:
        """Return true if on."""
        if self._value is None:
            return None
        return str(self._value).lower() == self.entity_description.on_value
