"""Tests for the entities, actions and connection handling."""

import asyncio
from datetime import timedelta
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
)
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
import voluptuous as vol

from custom_components.pixelblaze.const import CONF_PATTERN_CONTROLS, DOMAIN

from .conftest import CHIP_ID
from .fake_pixelblaze import RAINBOW, SPARKLE, SPARKLE_2, FakePixelblaze

LIGHT = "light.curtain"


async def call(hass: HomeAssistant, domain: str, service: str, entity: str, **data):
    result = await hass.services.async_call(
        domain, service, {"entity_id": entity, **data}, blocking=True
    )
    await settle(hass)
    return result


async def settle(hass: HomeAssistant) -> None:
    """Let frames cross the socket."""
    await asyncio.sleep(0.05)
    await hass.async_block_till_done()


async def tick(hass: HomeAssistant, seconds: int) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await settle(hass)


async def test_light(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    state = hass.states.get(LIGHT)
    assert state.state == "on"
    assert state.attributes["brightness"] == round(0.3 * 255)
    assert state.attributes["effect"] == "Rainbow"
    assert state.attributes["effect_list"] == [
        "Rainbow",
        "Sparkle (bbbbb)",
        "Sparkle (ccccc)",
    ]

    await call(hass, "light", "turn_on", LIGHT, brightness=51, effect="Sparkle (ccccc)")
    assert device.config["brightness"] == 0.2
    assert device.active == SPARKLE_2
    assert hass.states.get(LIGHT).attributes["effect"] == "Sparkle (ccccc)"
    assert not any(message.get("save") for message in device.received)

    with pytest.raises(ServiceValidationError):
        await call(hass, "light", "turn_on", LIGHT, effect="Nope")


async def test_off_and_on_v4(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    await call(hass, "light", "turn_off", LIGHT)
    assert device.config["power"] == 0
    assert device.config["brightness"] == 0.3
    assert hass.states.get(LIGHT).state == "off"

    device.received.clear()
    await call(hass, "light", "turn_on", LIGHT, effect="Sparkle (bbbbb)", brightness=26)
    order = [next(iter(message)) for message in device.received]
    assert order == ["activeProgramId", "brightness", "power"]
    assert hass.states.get(LIGHT).state == "on"


@pytest.mark.parametrize("firmware_v4", [False])
async def test_off_and_on_v3(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    await call(hass, "light", "turn_off", LIGHT)
    assert device.config["brightness"] == 0
    assert hass.states.get(LIGHT).state == "off"
    await call(hass, "light", "turn_on", LIGHT)
    assert device.config["brightness"] == 0.3
    assert not device.sent("power")


@pytest.mark.parametrize("firmware_v4", [False])
@pytest.mark.parametrize(("stored", "expected"), [(0.45, 0.45), (None, 0.2)])
async def test_brightness_after_restart(
    hass: HomeAssistant, device: FakePixelblaze, stored: float | None, expected: float
) -> None:
    """Turning on never jumps to full, even with nothing to go back to."""
    device.config["brightness"] = 0
    if stored:
        mock_restore_cache_with_extra_data(
            hass, [(State(LIGHT, "off"), {"last_brightness": stored})]
        )
    entry = MockConfigEntry(
        domain=DOMAIN, title="Curtain", data={CONF_HOST: "127.0.0.1"}, unique_id=CHIP_ID
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await call(hass, "light", "turn_on", LIGHT)
    assert device.config["brightness"] == expected


async def test_controls(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    assert hass.states.get("number.curtain_my_speed") is None
    await call(
        hass, "select", "select_option", "select.curtain_pattern",
        option="Sparkle (bbbbb)",
    )  # fmt: skip
    controls = device.patterns[SPARKLE][1]

    assert hass.states.get("number.curtain_my_speed").state == "50.0"
    await call(hass, "number", "set_value", "number.curtain_my_speed", value=75)
    assert controls["sliderMySpeed"] == 0.75
    assert hass.states.get("number.curtain_my_speed").state == "75.0"

    await call(hass, "number", "set_value", "number.curtain_count", value=-3.5)
    assert controls["inputNumberCount"] == -3.5

    await call(hass, "switch", "turn_on", "switch.curtain_mirror")
    assert controls["toggleMirror"] == 1
    assert hass.states.get("switch.curtain_mirror").state == "on"

    await call(hass, "button", "press", "button.curtain_fire")
    assert device.sent("setControls")[-1] == {"triggerFire": 1}

    color = hass.states.get("light.curtain_color")
    assert color.attributes["hs_color"] == (180, 100)
    assert color.attributes["brightness"] == 204
    await call(hass, "light", "turn_off", "light.curtain_color")
    assert controls["hsvPickerColor"] == [0.5, 1, 0]
    await call(hass, "light", "turn_on", "light.curtain_color", hs_color=[90, 50])
    assert controls["hsvPickerColor"] == [0.25, 0.5, 0.8]

    await call(hass, "light", "turn_on", "light.curtain_edge", hs_color=[120, 100])
    assert controls["rgbPickerEdge"] == [0, 1, 0]

    # Another pattern, chosen on the device itself, does not have them.
    device.active = RAINBOW
    await device.push(device.program())
    await settle(hass)
    assert hass.states.get("number.curtain_my_speed").state == "unavailable"
    assert hass.states.get(LIGHT).attributes["effect"] == "Rainbow"


async def test_controls_can_be_turned_off(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    device.active = SPARKLE
    await device.push(device.program())
    await settle(hass)
    registry = er.async_get(hass)
    assert registry.async_get("number.curtain_my_speed")

    flow = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(
        flow["flow_id"], {CONF_PATTERN_CONTROLS: False}
    )
    await settle(hass)
    assert entry.state is ConfigEntryState.LOADED
    assert registry.async_get("number.curtain_my_speed") is None
    assert registry.async_get("number.curtain_brightness_limit")


async def test_settings_and_sequencer(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    limit = "number.curtain_brightness_limit"
    assert hass.states.get(limit).state == "40"
    await call(hass, "number", "set_value", limit, value=25)
    assert device.received[-1] == {"maxBrightness": 25, "save": True}

    sequencer = "switch.curtain_sequencer"
    assert hass.states.get(sequencer).state == "unavailable"
    await call(
        hass, "select", "select_option", "select.curtain_sequencer_mode",
        option="shuffle",
    )  # fmt: skip
    assert device.sequencer == {"sequencerMode": 1, "runSequencer": True}
    assert hass.states.get(sequencer).state == "on"
    await call(hass, "switch", "turn_off", sequencer)
    assert device.sequencer == {"sequencerMode": 1, "runSequencer": False}
    await call(hass, "button", "press", "button.curtain_next_pattern")
    assert device.sent("nextProgram")


async def test_actions(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    await call(hass, DOMAIN, "set_variables", LIGHT, variables={"speed": 1, "on": True})
    assert device.vars["speed"] == 1
    assert device.vars["on"] == 1
    result = await hass.services.async_call(
        DOMAIN,
        "get_variables",
        {"entity_id": LIGHT},
        blocking=True,
        return_response=True,
    )
    assert result[LIGHT]["variables"]["speed"] == 1
    assert result[LIGHT]["pattern"] == "Rainbow"
    await call(
        hass, DOMAIN, "set_controls", LIGHT, controls={"sliderA": 0.1}, save=True
    )
    assert device.received[-1] == {"setControls": {"sliderA": 0.1}, "save": True}
    for bad in ({"speed": "fast"}, {"speed": float("nan")}, {}):
        with pytest.raises(vol.Invalid):
            await call(hass, DOMAIN, "set_variables", LIGHT, variables=bad)


async def test_changes_made_elsewhere(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    await device.push({"brightness": 0.6, "power": 1})
    await settle(hass)
    assert hass.states.get(LIGHT).attributes["brightness"] == 153

    device.config["brightness"] = 0.1
    await tick(hass, 61)
    assert hass.states.get(LIGHT).attributes["brightness"] == 26


async def test_reconnect(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    await device.drop()
    await settle(hass)
    assert hass.states.get(LIGHT).state == "on"
    await tick(hass, 3)
    assert device.clients
    assert hass.states.get(LIGHT).state == "on"


async def test_unreachable_then_back(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    port = device.port
    await device.stop()
    await tick(hass, 3)
    assert hass.states.get(LIGHT).state == "unavailable"
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.async_run(entry.runtime_data.client.set_brightness(1))
    await device.start(port=port)
    await tick(hass, 20)
    assert hass.states.get(LIGHT).state == "on"


async def test_silent_device_is_noticed(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    device.mute = True
    with patch("custom_components.pixelblaze.client.REPLY_TIMEOUT", 0.01):
        await tick(hass, 61)
    assert hass.states.get(LIGHT).state == "unavailable"
    device.mute = False
    await tick(hass, 80)
    assert hass.states.get(LIGHT).state == "on"


async def test_follows_new_address(
    hass: HomeAssistant,
    device: FakePixelblaze,
    entry: MockConfigEntry,
    discovered: dict[str, str],
) -> None:
    hass.config_entries.async_update_entry(entry, data={CONF_HOST: "127.0.0.9"})
    entry.runtime_data.client.host = "127.0.0.9"
    discovered["127.0.0.1"] = CHIP_ID
    port = device.port
    await device.stop()
    await tick(hass, 3)
    assert entry.data[CONF_HOST] == "127.0.0.1"
    await device.start(port=port)
    await tick(hass, 20)
    assert hass.states.get(LIGHT).state == "on"


async def test_stats_are_throttled(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    assert hass.states.get("sensor.curtain_frame_rate").state == "42.0"
    await device.push({"fps": 10})
    await settle(hass)
    assert hass.states.get("sensor.curtain_frame_rate").state == "42.0"


async def test_unload_and_retry(
    hass: HomeAssistant, device: FakePixelblaze, entry: MockConfigEntry
) -> None:
    assert await hass.config_entries.async_unload(entry.entry_id)
    await settle(hass)
    assert not device.clients
    await device.stop()
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_diagnostics(
    hass: HomeAssistant, hass_client, entry: MockConfigEntry
) -> None:
    result = await get_diagnostics_for_config_entry(hass, hass_client, entry)
    assert result["entry"][CONF_HOST] == "**REDACTED**"
    assert result["state"]["config"]["pixelCount"] == 1040
