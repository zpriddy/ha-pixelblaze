"""Fixtures."""

from collections.abc import AsyncGenerator, Generator
from unittest.mock import patch

from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_socket import socket_allow_hosts

from custom_components.pixelblaze.const import DOMAIN

from .fake_pixelblaze import FakePixelblaze

CHIP_ID = "00c0ffee"


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations: None) -> None:
    pass


@pytest.fixture
def discovered() -> dict[str, str]:
    """Devices that answer on UDP, by address."""
    return {}


@pytest.fixture(autouse=True)
def _discovery(discovered: dict[str, str]) -> Generator[None]:
    async def _discover(hass: HomeAssistant) -> dict[str, str]:
        return discovered

    with (
        patch("custom_components.pixelblaze.config_flow.async_discover", _discover),
        patch("custom_components.pixelblaze.coordinator.async_discover", _discover),
    ):
        yield


@pytest.fixture
def firmware_v4() -> bool:
    return True


@pytest.fixture
async def device(
    socket_enabled: None, firmware_v4: bool
) -> AsyncGenerator[FakePixelblaze]:
    # The others are addresses where nothing answers.
    socket_allow_hosts(["127.0.0.1", "127.0.0.2", "127.0.0.9"])
    fake = FakePixelblaze(power=firmware_v4)
    await fake.start()
    with patch("custom_components.pixelblaze.client.WEBSOCKET_PORT", fake.port):
        yield fake
    await fake.stop()


@pytest.fixture
async def entry(hass: HomeAssistant, device: FakePixelblaze) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN, title="Curtain", data={CONF_HOST: "127.0.0.1"}, unique_id=CHIP_ID
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
