"""Buttons for Pixelblaze: next pattern and the triggers of a pattern."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import PixelblazeConfigEntry, PixelblazeCoordinator
from .entity import PixelblazeControlEntity, PixelblazeEntity, async_setup_controls

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PixelblazeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons."""
    async_add_entities([NextPatternButton(entry.runtime_data)])
    async_setup_controls(entry, async_add_entities, {"trigger": PixelblazeTrigger})


class NextPatternButton(PixelblazeEntity, ButtonEntity):
    """Skips to the next pattern of the shuffle or playlist."""

    _attr_translation_key = "next_pattern"

    def __init__(self, coordinator: PixelblazeCoordinator) -> None:
        """Initialize the button."""
        super().__init__(coordinator, "next_pattern")

    @property
    def available(self) -> bool:
        """Return whether there is a shuffle or playlist to skip in."""
        return super().available and bool(
            self.state_data.sequencer.get("sequencerMode")
        )

    async def async_press(self) -> None:
        """Skip to the next pattern."""
        await self.coordinator.async_run(self.client.next_pattern())


class PixelblazeTrigger(PixelblazeControlEntity, ButtonEntity):
    """A trigger control."""

    _attr_translation_key = "trigger"

    async def async_press(self) -> None:
        """Fire the trigger."""
        await self.async_set_control(1)
