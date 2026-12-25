"""Keeps the connection to one Pixelblaze and its state."""

from __future__ import annotations

from collections.abc import Awaitable
import time

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import PixelblazeClient, PixelblazeError, PixelblazeState
from .const import (
    DOMAIN,
    LOGGER,
    PATTERN_LIST_INTERVAL,
    RETRY_INTERVAL,
    SCAN_INTERVAL,
    STATS_INTERVAL,
)
from .discovery import async_discover

RECONNECT_DELAY = 2

type PixelblazeConfigEntry = ConfigEntry[PixelblazeCoordinator]


class PixelblazeCoordinator(DataUpdateCoordinator[PixelblazeState]):
    """Passes on what the device pushes, and re-reads its settings now and then."""

    config_entry: PixelblazeConfigEntry

    def __init__(self, hass: HomeAssistant, entry: PixelblazeConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass, LOGGER, config_entry=entry, name=DOMAIN, update_interval=SCAN_INTERVAL
        )
        self.client = PixelblazeClient(
            async_get_clientsession(hass),
            entry.data[CONF_HOST],
            on_update=self._handle_push,
            on_disconnect=self._handle_disconnect,
        )
        self.data = self.client.state
        self.device_uid = entry.unique_id or entry.entry_id
        self._cancel_reconnect: CALLBACK_TYPE | None = None
        self._patterns_read = float("-inf")
        self._stats_shown = float("-inf")

    async def _async_update_data(self) -> PixelblazeState:
        reconnecting = not self.client.connected
        try:
            await self.client.refresh()
            age = time.monotonic() - self._patterns_read
            if (
                reconnecting
                or age > PATTERN_LIST_INTERVAL.total_seconds()
                or self.data.active_pattern_id not in self.data.patterns
            ):
                await self.client.refresh_patterns()
                self._patterns_read = time.monotonic()
        except PixelblazeError as err:
            await self.client.close()
            self.update_interval = RETRY_INTERVAL
            if self.last_update_success:
                await self._async_find_new_address()
            raise UpdateFailed(str(err)) from err
        self.update_interval = SCAN_INTERVAL
        return self.data

    async def async_run(self, command: Awaitable[None]) -> None:
        """Run a command for an entity, reporting a failure to the user."""
        try:
            await command
        except PixelblazeError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    async def async_shutdown(self) -> None:
        """Close the connection."""
        await super().async_shutdown()
        if self._cancel_reconnect:
            self._cancel_reconnect()
            self._cancel_reconnect = None
        await self.client.close()

    async def _async_find_new_address(self) -> None:
        """Follow the device if its address changed."""
        if (chip_id := self.config_entry.unique_id) is None:
            return
        for host, found_id in (await async_discover(self.hass)).items():
            if found_id == chip_id and host != self.client.host:
                LOGGER.info("Pixelblaze moved from %s to %s", self.client.host, host)
                self.client.host = host
                self.hass.config_entries.async_update_entry(
                    self.config_entry, data={**self.config_entry.data, CONF_HOST: host}
                )
                return

    @callback
    def _handle_push(self, keys: set[str]) -> None:
        if "fps" in keys:
            # Sent every second. Passing each on would flood the recorder.
            if time.monotonic() - self._stats_shown < STATS_INTERVAL.total_seconds():
                return
            self._stats_shown = time.monotonic()
        if keys == {"ack"} or keys == {"vars"}:
            return
        self.async_update_listeners()

    @callback
    def _handle_disconnect(self) -> None:
        LOGGER.debug("Connection to %s closed", self.client.host)
        if self._cancel_reconnect or self._shutdown_requested:
            return

        async def _reconnect(_now: object) -> None:
            self._cancel_reconnect = None
            await self.async_refresh()

        # A dropped connection is routine, so entities only become unavailable
        # when reconnecting fails.
        self._cancel_reconnect = async_call_later(
            self.hass, RECONNECT_DELAY, _reconnect
        )
