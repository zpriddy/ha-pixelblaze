"""Switches for Pixelblaze: the sequencer and the toggles of a pattern."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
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
    """Set up the switches."""
    async_add_entities([SequencerSwitch(entry.runtime_data)])
    async_setup_controls(entry, async_add_entities, {"toggle": PixelblazeToggle})


class SequencerSwitch(PixelblazeEntity, SwitchEntity):
    """Plays or pauses the shuffle or playlist."""

    _attr_translation_key = "sequencer"

    def __init__(self, coordinator: PixelblazeCoordinator) -> None:
        """Initialize the switch."""
        super().__init__(coordinator, "sequencer")

    @property
    def available(self) -> bool:
        """Return whether there is a shuffle or playlist to play."""
        return super().available and bool(
            self.state_data.sequencer.get("sequencerMode")
        )

    @property
    def is_on(self) -> bool:
        """Return whether the sequencer is playing."""
        return bool(self.state_data.sequencer.get("runSequencer"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Play."""
        await self.coordinator.async_run(self.client.set_sequencer_running(True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Pause."""
        await self.coordinator.async_run(self.client.set_sequencer_running(False))


class PixelblazeToggle(PixelblazeControlEntity, SwitchEntity):
    """A toggle control."""

    _attr_translation_key = "toggle"

    @property
    def is_on(self) -> bool:
        """Return whether the toggle is on."""
        return bool(self.control_value)

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the toggle on."""
        await self.async_set_control(1)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the toggle off."""
        await self.async_set_control(0)
