"""Base entities for Pixelblaze."""

from __future__ import annotations

from collections.abc import Callable
import re
from typing import Any

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .client import PixelblazeClient, PixelblazeState
from .const import CONF_PATTERN_CONTROLS, DOMAIN
from .coordinator import PixelblazeConfigEntry, PixelblazeCoordinator

CONTROL_UID = "_control_"


class PixelblazeEntity(CoordinatorEntity[PixelblazeCoordinator]):
    """An entity of a Pixelblaze."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PixelblazeCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.device_uid}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.device_uid)},
            manufacturer="ElectroMage",
            model="Pixelblaze",
            name=self.state_data.name,
            sw_version=self.state_data.version,
            configuration_url=f"http://{coordinator.client.host}",
        )

    @property
    def client(self) -> PixelblazeClient:
        """Return the connection to the device."""
        return self.coordinator.client

    @property
    def state_data(self) -> PixelblazeState:
        """Return what is known about the device."""
        return self.coordinator.client.state


class PixelblazeControlEntity(PixelblazeEntity):
    """A UI control exported by patterns.

    Patterns that export the same control share the entity. It is unavailable
    while the running pattern does not have the control.
    """

    def __init__(
        self, coordinator: PixelblazeCoordinator, control: str, prefix: str
    ) -> None:
        """Initialize the control."""
        super().__init__(coordinator, f"{CONTROL_UID[1:]}{control}")
        self.control = control
        self._attr_name = control_name(control, prefix)

    @property
    def available(self) -> bool:
        """Return whether the running pattern has this control."""
        return super().available and self.control in self.state_data.controls

    @property
    def control_value(self) -> Any:
        """Return the raw value of the control."""
        return self.state_data.controls.get(self.control)

    async def async_set_control(self, value: Any) -> None:
        """Send a new value."""
        await self.coordinator.async_run(
            self.client.set_controls({self.control: value})
        )


def control_name(control: str, prefix: str) -> str:
    """Turn sliderMySpeed into "My speed"."""
    words = re.sub(
        r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])|_+",
        " ",
        control.removeprefix(prefix),
    ).split()
    if not words:
        return control
    return " ".join(
        [words[0], *(word if word.isupper() else word.lower() for word in words[1:])]
    )


@callback
def async_setup_controls(
    entry: PixelblazeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    prefixes: dict[str, Callable[[PixelblazeCoordinator, str, str], Entity]],
) -> None:
    """Add an entity for each control the first time a pattern shows it."""
    if not entry.options.get(CONF_PATTERN_CONTROLS, True):
        return
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _add_new() -> None:
        new = []
        for control in coordinator.client.state.controls:
            if control in known:
                continue
            for prefix, factory in prefixes.items():
                if control.startswith(prefix):
                    known.add(control)
                    new.append(factory(coordinator, control, prefix))
                    break
        if new:
            async_add_entities(new)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))
