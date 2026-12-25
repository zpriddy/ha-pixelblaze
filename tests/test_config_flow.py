"""Tests for adding a Pixelblaze."""

from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.pixelblaze.const import DOMAIN

from .conftest import CHIP_ID
from .fake_pixelblaze import FakePixelblaze

DHCP = DhcpServiceInfo(
    ip="127.0.0.1", hostname="pixelblaze_1", macaddress="aabbccddeeff"
)


@pytest.mark.parametrize("typed", ["127.0.0.1", " http://127.0.0.1/ "])
async def test_user(
    hass: HomeAssistant,
    device: FakePixelblaze,
    discovered: dict[str, str],
    typed: str,
) -> None:
    discovered["127.0.0.1"] = CHIP_ID
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    options = flow["data_schema"].schema[CONF_HOST].config["options"]
    assert options == ["127.0.0.1"]
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_HOST: typed}
    )
    assert result["type"] == "create_entry"
    assert result["title"] == "Curtain"
    assert result["data"] == {CONF_HOST: "127.0.0.1"}
    assert result["result"].unique_id == CHIP_ID


async def test_user_cannot_connect_then_recovers(
    hass: HomeAssistant, device: FakePixelblaze
) -> None:
    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_HOST: "127.0.0.2"}
    )
    assert result["errors"] == {"base": "cannot_connect"}
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_HOST: "127.0.0.1"}
    )
    assert result["type"] == "create_entry"
    assert result["result"].unique_id is None


async def test_dhcp(hass: HomeAssistant, device: FakePixelblaze) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=DHCP
    )
    assert result["step_id"] == "confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] == "create_entry"
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=DHCP
    )
    assert result["reason"] == "already_configured"


async def test_dhcp_new_address(
    hass: HomeAssistant, device: FakePixelblaze, discovered: dict[str, str]
) -> None:
    discovered["127.0.0.1"] = CHIP_ID
    entry = MockConfigEntry(
        domain=DOMAIN, data={CONF_HOST: "10.0.0.9"}, unique_id=CHIP_ID
    )
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=DHCP
    )
    assert result["reason"] == "already_configured"
    assert entry.data[CONF_HOST] == "127.0.0.1"


@pytest.mark.parametrize(
    ("found", "reason"),
    [(CHIP_ID, "reconfigure_successful"), ("12345678", "wrong_device")],
)
async def test_reconfigure(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    discovered: dict[str, str],
    found: str,
    reason: str,
) -> None:
    discovered["127.0.0.1"] = found
    flow = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {CONF_HOST: "127.0.0.1"}
    )
    await hass.async_block_till_done()
    assert result["reason"] == reason
