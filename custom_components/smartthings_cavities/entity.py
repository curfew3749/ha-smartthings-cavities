"""Base entity for extra SmartThings components."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity, EntityDescription

from .const import DOMAIN, MAIN, SMARTTHINGS_DOMAIN


@dataclass(frozen=True, kw_only=True)
class CavityDescription(EntityDescription):
    """Describe one SmartThings capability attribute."""

    capability: str
    attribute: str
    label: str
    # Components the core integration already covers for this capability.
    skip_components: tuple[str, ...] = ()


def component_label(component: str) -> str:
    """cavity-02 -> Cavity 2."""
    head, _, num = component.partition("-")
    if num.isdigit():
        return f"{head.replace('_', ' ').title()} {int(num)}"
    return component.replace("-", " ").replace("_", " ").title()


def iter_matches(hass, data, descriptions):
    """Yield (client, device, parent, component, description) per extra component.

    parent is the identifier of the matching device that the built-in SmartThings
    integration created, if it exists, so ours can show "Connected via" it.
    """
    registry = dr.async_get(hass)
    for device in data.devices.values():
        parent = (SMARTTHINGS_DOMAIN, device.device.device_id)
        if registry.async_get_device(identifiers={parent}) is None:
            parent = None
        for component, caps in device.status.items():
            if component == MAIN:
                continue
            disabled = _disabled(caps)
            for desc in descriptions:
                if (
                    component not in desc.skip_components
                    and desc.capability in caps
                    and desc.capability not in disabled
                    and desc.attribute in caps[desc.capability]
                ):
                    yield data.client, device, parent, component, desc


def _disabled(caps: dict) -> set[str]:
    try:
        value = caps["custom.disabledCapabilities"]["disabledCapabilities"].value
    except KeyError:
        return set()
    return set(value or [])


class CavityEntity(Entity):
    """Entity bound to one capability attribute on a non-main component."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    entity_description: CavityDescription

    def __init__(
        self,
        client,
        device,
        parent: tuple[str, str] | None,
        component: str,
        description: CavityDescription,
    ) -> None:
        """Initialize."""
        self.entity_description = description
        self._client = client
        self._device_id = device.device.device_id
        self._component = component
        self._value: Any = device.status[component][description.capability][
            description.attribute
        ].value
        self._attr_name = description.label.capitalize()
        self._attr_unique_id = (
            f"{self._device_id}_{component}_{description.capability}_{description.attribute}"
        )
        # One device per cavity (e.g. "Kitchen Oven Cavity 2"), linked to the
        # appliance device that the core SmartThings integration created.
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{self._device_id}_{component}")},
            name=f"{device.device.label} {component_label(component)}",
        )
        if parent:
            self._attr_device_info["via_device"] = parent
        self._attr_available = device.online

    async def async_added_to_hass(self) -> None:
        """Subscribe to SmartThings events."""
        await super().async_added_to_hass()
        self.async_on_remove(
            self._client.add_device_capability_event_listener(
                self._device_id,
                self._component,
                self.entity_description.capability,
                self._on_event,
            )
        )
        self.async_on_remove(
            self._client.add_device_availability_event_listener(
                self._device_id, self._on_health
            )
        )

    @callback
    def _on_event(self, event) -> None:
        if event.attribute != self.entity_description.attribute:
            return
        self._value = event.value
        self.async_write_ha_state()

    @callback
    def _on_health(self, event) -> None:
        self._attr_available = str(event.status).lower() != "offline"
        self.async_write_ha_state()
