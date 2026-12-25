"""Config flow for Pixelblaze."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import SelectSelector, SelectSelectorConfig
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
import voluptuous as vol

from .client import PixelblazeClient, PixelblazeError
from .const import CONF_PATTERN_CONTROLS, DOMAIN
from .coordinator import PixelblazeConfigEntry
from .discovery import async_discover


def _clean_host(value: str) -> str:
    """Accept an address copied from the browser too."""
    value = value.strip()
    return urlsplit(value if "//" in value else f"//{value}").hostname or value


class PixelblazeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Adds a Pixelblaze."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the flow."""
        self._found: dict[str, str] | None = None
        self._host = ""
        self._name = ""

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: PixelblazeConfigEntry,
    ) -> PixelblazeOptionsFlow:
        """Return the options flow."""
        return PixelblazeOptionsFlow()

    async def async_step_user(
        self, user_input: Mapping[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Let the user pick a device that was found, or type an address."""
        errors = {}
        if self._found is None:
            self._found = await async_discover(self.hass)
        if user_input is not None:
            host = _clean_host(user_input[CONF_HOST])
            if name := await self._async_get_name(host):
                await self._async_identify(host)
                return self.async_create_entry(title=name, data={CONF_HOST: host})
            errors["base"] = "cannot_connect"

        configured = {entry.data[CONF_HOST] for entry in self._async_current_entries()}
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_HOST): SelectSelector(
                            SelectSelectorConfig(
                                options=sorted(set(self._found) - configured),
                                custom_value=True,
                            )
                        )
                    }
                ),
                user_input,
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: Mapping[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address of a device."""
        errors = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            host = _clean_host(user_input[CONF_HOST])
            if await self._async_get_name(host):
                chip_id = (await async_discover(self.hass)).get(host)
                if chip_id and entry.unique_id and chip_id != entry.unique_id:
                    return self.async_abort(reason="wrong_device")
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_HOST: host}
                )
            errors["base"] = "cannot_connect"
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required(CONF_HOST): str}), user_input or entry.data
            ),
            errors=errors,
        )

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Handle a device that joined the network."""
        self._host = discovery_info.ip
        self._async_abort_entries_match({CONF_HOST: self._host})
        self._found = await async_discover(self.hass)
        await self._async_identify(self._host)
        if not (name := await self._async_get_name(self._host)):
            return self.async_abort(reason="cannot_connect")
        self._name = name
        self.context["title_placeholders"] = {"name": name}
        return await self.async_step_confirm()

    async def async_step_confirm(
        self, user_input: Mapping[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding a discovered device."""
        if user_input is not None:
            return self.async_create_entry(
                title=self._name, data={CONF_HOST: self._host}
            )
        self._set_confirm_only()
        return self.async_show_form(
            step_id="confirm",
            description_placeholders={"name": self._name, "host": self._host},
        )

    async def _async_identify(self, host: str) -> None:
        """Abort if the device is already added, updating its address if needed."""
        self._async_abort_entries_match({CONF_HOST: host})
        if chip_id := (self._found or {}).get(host):
            await self.async_set_unique_id(chip_id, raise_on_progress=False)
            self._abort_if_unique_id_configured(updates={CONF_HOST: host})

    async def _async_get_name(self, host: str) -> str | None:
        """Return the name of the device, or None if it is not a Pixelblaze."""
        client = PixelblazeClient(async_get_clientsession(self.hass), host)
        try:
            await client.refresh()
        except PixelblazeError:
            return None
        finally:
            await client.close()
        return client.state.name


class PixelblazeOptionsFlow(OptionsFlowWithReload):
    """Changes the options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_PATTERN_CONTROLS,
                        default=self.config_entry.options.get(
                            CONF_PATTERN_CONTROLS, True
                        ),
                    ): bool
                }
            ),
        )
