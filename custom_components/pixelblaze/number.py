"""Numbers for Pixelblaze: device settings and the sliders of a pattern."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import PixelblazeConfigEntry, PixelblazeCoordinator
from .entity import PixelblazeControlEntity, PixelblazeEntity, async_setup_controls

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class PixelblazeNumberDescription(NumberEntityDescription):
    """Describes a device setting."""

    setting: str


NUMBERS = (
    PixelblazeNumberDescription(
        key="brightness_limit",
        translation_key="brightness_limit",
        setting="maxBrightness",
        entity_category=EntityCategory.CONFIG,
        native_min_value=1,
        native_max_value=100,
        native_step=1,
        native_unit_of_measurement=PERCENTAGE,
        mode=NumberMode.BOX,
    ),
    PixelblazeNumberDescription(
        key="shuffle_time",
        translation_key="shuffle_time",
        setting="sequenceTimer",
        entity_category=EntityCategory.CONFIG,
        native_min_value=1,
        native_max_value=86400,
        native_step=1,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        mode=NumberMode.BOX,
    ),
    PixelblazeNumberDescription(
        key="crossfade",
        translation_key="crossfade",
        setting="transitionDuration",
        entity_category=EntityCategory.CONFIG,
        native_min_value=0,
        native_max_value=60,
        native_step=0.1,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        mode=NumberMode.BOX,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PixelblazeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the numbers."""
    coordinator = entry.runtime_data
    async_add_entities(
        PixelblazeSetting(coordinator, description)
        for description in NUMBERS
        if description.setting in coordinator.client.state.config
    )
    async_setup_controls(
        entry,
        async_add_entities,
        {"slider": PixelblazeSlider, "inputNumber": PixelblazeInputNumber},
    )


class PixelblazeSetting(PixelblazeEntity, NumberEntity):
    """A setting that is saved on the device."""

    entity_description: PixelblazeNumberDescription

    def __init__(
        self,
        coordinator: PixelblazeCoordinator,
        description: PixelblazeNumberDescription,
    ) -> None:
        """Initialize the setting."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> float | None:
        """Return the setting."""
        return self.state_data.config.get(self.entity_description.setting)

    async def async_set_native_value(self, value: float) -> None:
        """Change the setting."""
        if self.entity_description.native_step == 1:
            value = int(value)
        await self.coordinator.async_run(
            self.client.set_setting(self.entity_description.setting, value)
        )


class PixelblazeSlider(PixelblazeControlEntity, NumberEntity):
    """A slider control. Patterns see 0 to 1, shown here as a percentage."""

    _attr_translation_key = "slider"
    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 0.1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    @property
    def native_value(self) -> float | None:
        """Return the position of the slider."""
        value = self.control_value
        return round(value * 100, 1) if isinstance(value, int | float) else None

    async def async_set_native_value(self, value: float) -> None:
        """Move the slider."""
        await self.async_set_control(round(value / 100, 4))


class PixelblazeInputNumber(PixelblazeControlEntity, NumberEntity):
    """A number input control, limited only by what a Pixelblaze can represent."""

    _attr_translation_key = "input_number"
    _attr_native_min_value = -32768
    _attr_native_max_value = 32767
    _attr_native_step = 0.001
    _attr_mode = NumberMode.BOX

    @property
    def native_value(self) -> float | None:
        """Return the number."""
        value = self.control_value
        return round(value, 4) if isinstance(value, int | float) else None

    async def async_set_native_value(self, value: float) -> None:
        """Enter a number."""
        await self.async_set_control(value)
