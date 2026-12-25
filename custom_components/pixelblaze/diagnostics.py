"""Diagnostics for Pixelblaze."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .coordinator import PixelblazeConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: PixelblazeConfigEntry
) -> dict[str, Any]:
    """Return what the device last reported."""
    return {
        "entry": async_redact_data(dict(entry.data), {CONF_HOST}),
        "options": dict(entry.options),
        "connected": entry.runtime_data.client.connected,
        "state": async_redact_data(
            asdict(entry.runtime_data.client.state), {"timezone", "chipId"}
        ),
    }
