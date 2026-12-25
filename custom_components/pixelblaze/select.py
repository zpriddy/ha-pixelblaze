"""Selects for Pixelblaze: the pattern and the sequencer mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import SEQUENCER_MODES
from .coordinator import PixelblazeConfigEntry, PixelblazeCoordinator
from .entity import PixelblazeEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PixelblazeConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the selects."""
    async_add_entities(
        [PatternSelect(entry.runtime_data), SequencerModeSelect(entry.runtime_data)]
    )


class PatternSelect(PixelblazeEntity, SelectEntity):
    """Selects a saved pattern."""

    _attr_translation_key = "pattern"

    def __init__(self, coordinator: PixelblazeCoordinator) -> None:
        """Initialize the select."""
        super().__init__(coordinator, "pattern")

    @property
    def options(self) -> list[str]:
        """Return the saved patterns."""
        return list(self.state_data.pattern_labels)

    @property
    def current_option(self) -> str | None:
        """Return the running pattern, if it is a saved one."""
        active = self.state_data.active_pattern
        return active if active in self.state_data.pattern_labels else None

    async def async_select_option(self, option: str) -> None:
        """Switch to a pattern."""
        await self.coordinator.async_run(
            self.client.set_pattern(self.state_data.pattern_labels[option])
        )


class SequencerModeSelect(PixelblazeEntity, SelectEntity):
    """Selects how the device moves through patterns by itself."""

    _attr_translation_key = "sequencer_mode"
    _attr_options = list(SEQUENCER_MODES)

    def __init__(self, coordinator: PixelblazeCoordinator) -> None:
        """Initialize the select."""
        super().__init__(coordinator, "sequencer_mode")

    @property
    def current_option(self) -> str | None:
        """Return the mode."""
        current = self.state_data.sequencer.get("sequencerMode")
        return next(
            (name for name, mode in SEQUENCER_MODES.items() if mode == current), None
        )

    async def async_select_option(self, option: str) -> None:
        """Change the mode."""
        await self.coordinator.async_run(
            self.client.set_sequencer_mode(SEQUENCER_MODES[option])
        )
