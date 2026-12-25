"""Sensors for Pixelblaze."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import PixelblazeConfigEntry
from .entity import PixelblazeEntity

PARALLEL_UPDATES = 0

FPS = SensorEntityDescription(
    key="fps",
    translation_key="fps",
    entity_category=EntityCategory.DIAGNOSTIC,
    native_unit_of_measurement="fps",
    state_class=SensorStateClass.MEASUREMENT,
    suggested_display_precision=0,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PixelblazeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the sensor."""
    async_add_entities([FrameRateSensor(entry.runtime_data, FPS.key)])


class FrameRateSensor(PixelblazeEntity, SensorEntity):
    """How fast the running pattern renders."""

    entity_description = FPS

    @property
    def native_value(self) -> float | None:
        """Return the frame rate."""
        fps = self.state_data.stats.get("fps")
        return round(fps, 1) if fps is not None else None
