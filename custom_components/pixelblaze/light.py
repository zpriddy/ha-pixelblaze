"""Lights for Pixelblaze: the LEDs, and the color pickers of a pattern."""

from __future__ import annotations

import colorsys
from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.restore_state import ExtraStoredData, RestoreEntity

from .const import DEFAULT_BRIGHTNESS, DOMAIN
from .coordinator import PixelblazeConfigEntry, PixelblazeCoordinator
from .entity import PixelblazeControlEntity, PixelblazeEntity, async_setup_controls

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PixelblazeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the lights."""
    async_add_entities([PixelblazeLight(entry.runtime_data)])
    async_setup_controls(
        entry,
        async_add_entities,
        {"hsvPicker": PixelblazeColorPicker, "rgbPicker": PixelblazeColorPicker},
    )


class LastBrightness(ExtraStoredData):
    """The brightness to go back to when turning on."""

    def __init__(self, value: float | None) -> None:
        """Initialize the stored data."""
        self.value = value

    def as_dict(self) -> dict[str, Any]:
        """Return the data to store."""
        return {"last_brightness": self.value}


class RememberBrightness(RestoreEntity):
    """Remembers the last brightness above zero, also across restarts."""

    _last_brightness: float | None = None

    @property
    def extra_restore_state_data(self) -> LastBrightness:
        """Return the brightness to store."""
        return LastBrightness(self._last_brightness)

    async def async_added_to_hass(self) -> None:
        """Restore the brightness."""
        await super().async_added_to_hass()
        if self._last_brightness is None and (
            stored := await self.async_get_last_extra_data()
        ):
            self._last_brightness = stored.as_dict().get("last_brightness")

    def _remember(self, brightness: float) -> None:
        if brightness > 0:
            self._last_brightness = brightness

    def _target(self, kwargs: dict[str, Any], current: float) -> float:
        """Return the brightness, 0 to 1, that turning on should lead to."""
        if ATTR_BRIGHTNESS in kwargs:
            return kwargs[ATTR_BRIGHTNESS] / 255
        return current or self._last_brightness or DEFAULT_BRIGHTNESS


class PixelblazeLight(RememberBrightness, PixelblazeEntity, LightEntity):
    """The LEDs, with the saved patterns as effects."""

    _attr_name = None
    _attr_translation_key = "main"
    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_supported_features = LightEntityFeature.EFFECT

    def __init__(self, coordinator: PixelblazeCoordinator) -> None:
        """Initialize the light."""
        super().__init__(coordinator, "light")
        self._update_attrs()

    @callback
    def _update_attrs(self) -> None:
        data = self.state_data
        self._remember(data.brightness)
        self._attr_is_on = data.is_on
        self._attr_brightness = round(data.brightness * 255)
        self._attr_effect_list = list(data.pattern_labels)
        self._attr_effect = data.active_pattern

    @callback
    def _handle_coordinator_update(self) -> None:
        self._update_attrs()
        super()._handle_coordinator_update()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn on, or change the brightness or pattern."""
        data = self.state_data
        pattern_id = None
        if effect := kwargs.get(ATTR_EFFECT):
            pattern_id = data.pattern_labels.get(effect)
            if pattern_id is None:
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="unknown_pattern",
                    translation_placeholders={"pattern": effect},
                )
        brightness = self._target(kwargs, data.brightness)
        was_on = data.is_on

        async def _apply() -> None:
            # Coming from off, load the pattern while dark so that the previous
            # one does not flash. When already on, set the level first so that a
            # bright pattern never starts at the old, higher level.
            if pattern_id and not was_on:
                await self.client.set_pattern(pattern_id)
            if brightness != data.brightness:
                await self.client.set_brightness(brightness)
            if pattern_id and was_on:
                await self.client.set_pattern(pattern_id)
            if data.has_power and not was_on:
                await self.client.set_power(True)

        await self.coordinator.async_run(_apply())

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn off. Firmware before v4 has no off, so it is dimmed to zero."""
        if self.state_data.has_power:
            await self.coordinator.async_run(self.client.set_power(False))
        else:
            await self.coordinator.async_run(self.client.set_brightness(0))

    async def async_set_variables(self, variables: dict[str, Any]) -> None:
        """Set exported variables of the running pattern."""
        await self.coordinator.async_run(self.client.set_variables(variables))

    async def async_get_variables(self) -> dict[str, Any]:
        """Return the exported variables of the running pattern."""
        result: dict[str, Any] = {}

        async def _read() -> None:
            result.update(await self.client.get_variables())

        await self.coordinator.async_run(_read())
        return {"pattern": self.state_data.active_pattern, "variables": result}

    async def async_set_controls(self, controls: dict[str, Any], save: bool) -> None:
        """Set controls of the running pattern."""
        await self.coordinator.async_run(self.client.set_controls(controls, save=save))


class PixelblazeColorPicker(RememberBrightness, PixelblazeControlEntity, LightEntity):
    """An hsvPicker or rgbPicker control."""

    _attr_translation_key = "color"
    _attr_color_mode = ColorMode.HS
    _attr_supported_color_modes = {ColorMode.HS}

    def __init__(
        self, coordinator: PixelblazeCoordinator, control: str, prefix: str
    ) -> None:
        """Initialize the color picker."""
        super().__init__(coordinator, control, prefix)
        self._is_rgb = prefix == "rgbPicker"
        self._remember(self._hsv[2])

    @property
    def _hsv(self) -> tuple[float, float, float]:
        value = self.control_value
        if not isinstance(value, list) or len(value) != 3:
            return (0.0, 0.0, 0.0)
        first, second, third = (min(1.0, max(0.0, float(part))) for part in value)
        if self._is_rgb:
            return colorsys.rgb_to_hsv(first, second, third)
        return (first, second, third)

    @callback
    def _handle_coordinator_update(self) -> None:
        self._remember(self._hsv[2])
        super()._handle_coordinator_update()

    @property
    def is_on(self) -> bool:
        """Return whether the color is not black."""
        return self._hsv[2] > 0

    @property
    def brightness(self) -> int:
        """Return the value part of the color."""
        return round(self._hsv[2] * 255)

    @property
    def hs_color(self) -> tuple[float, float]:
        """Return the hue and saturation."""
        return (self._hsv[0] * 360, self._hsv[1] * 100)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Change the color."""
        hue, saturation, value = self._hsv
        if ATTR_HS_COLOR in kwargs:
            hue = kwargs[ATTR_HS_COLOR][0] / 360
            saturation = kwargs[ATTR_HS_COLOR][1] / 100
        await self._async_set(hue, saturation, self._target(kwargs, value))

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Set the color to black."""
        await self._async_set(*self._hsv[:2], 0)

    async def _async_set(self, hue: float, saturation: float, value: float) -> None:
        color = (hue, saturation, value)
        if self._is_rgb:
            color = colorsys.hsv_to_rgb(*color)
        await self.async_set_control([round(part, 4) for part in color])
