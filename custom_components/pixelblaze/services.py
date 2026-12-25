"""Actions for things that have no entity, such as pattern variables."""

from __future__ import annotations

import math
from typing import Any

from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.core import HomeAssistant, SupportsResponse, callback
from homeassistant.helpers import config_validation as cv, service
import voluptuous as vol

from .const import DOMAIN


def _number(value: Any) -> float | int:
    # Pixelblaze has only numbers, so true and false are sent as 1 and 0.
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int | float) and math.isfinite(value):
        return value
    raise vol.Invalid("expected a number")


VALUES = vol.All({cv.string: vol.Any(_number, [_number])}, vol.Length(min=1))


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions. All of them target the main light of a Pixelblaze."""
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        "set_variables",
        entity_domain=LIGHT_DOMAIN,
        schema={vol.Required("variables"): VALUES},
        func="async_set_variables",
    )
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        "get_variables",
        entity_domain=LIGHT_DOMAIN,
        schema={},
        func="async_get_variables",
        supports_response=SupportsResponse.ONLY,
    )
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        "set_controls",
        entity_domain=LIGHT_DOMAIN,
        schema={
            vol.Required("controls"): VALUES,
            vol.Optional("save", default=False): cv.boolean,
        },
        func="async_set_controls",
    )
