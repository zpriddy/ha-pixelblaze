"""Async client for the Pixelblaze websocket API.

Protocol: https://electromage.com/docs/websockets-api
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import contextlib
from dataclasses import dataclass, field
import json
from typing import Any

import aiohttp

from .const import LOGGER, WEBSOCKET_PORT

CONNECT_TIMEOUT = 10
REPLY_TIMEOUT = 10

FRAME_PROGRAM_LIST = 0x07
FLAG_FIRST = 0x01
FLAG_LAST = 0x04

KEY_PATTERNS = "_patterns"


class PixelblazeError(Exception):
    """The Pixelblaze could not be reached or did not answer."""


@dataclass
class PixelblazeState:
    """Everything known about the device, updated in place as frames arrive."""

    config: dict[str, Any] = field(default_factory=dict)
    sequencer: dict[str, Any] = field(default_factory=dict)
    stats: dict[str, Any] = field(default_factory=dict)
    patterns: dict[str, str] = field(default_factory=dict)

    @property
    def name(self) -> str:
        """Return the name set on the device."""
        return self.config.get("name") or "Pixelblaze"

    @property
    def version(self) -> str | None:
        """Return the firmware version."""
        return self.config.get("ver")

    @property
    def brightness(self) -> float:
        """Return the brightness slider, 0 to 1."""
        return min(1.0, max(0.0, float(self.config.get("brightness") or 0)))

    @property
    def has_power(self) -> bool:
        """Return whether the firmware has an on/off state (v4 and later)."""
        return "power" in self.config

    @property
    def is_on(self) -> bool:
        """Return whether the LEDs are lit."""
        return self.brightness > 0 and bool(self.config.get("power", True))

    @property
    def active_pattern_id(self) -> str | None:
        """Return the id of the running pattern."""
        return self._active_program.get("activeProgramId") or None

    @property
    def active_pattern(self) -> str | None:
        """Return the label of the running pattern."""
        pattern_id = self.active_pattern_id
        for label, candidate in self.pattern_labels.items():
            if candidate == pattern_id:
                return label
        return self._active_program.get("name") or None

    @property
    def controls(self) -> dict[str, Any]:
        """Return the UI controls of the running pattern."""
        return self._active_program.get("controls") or {}

    @property
    def pattern_labels(self) -> dict[str, str]:
        """Return pattern ids by label. Repeated names get part of the id added."""
        names = list(self.patterns.values())
        labels = {
            name if names.count(name) == 1 else f"{name} ({pattern_id[:5]})": pattern_id
            for pattern_id, name in self.patterns.items()
        }
        return dict(sorted(labels.items(), key=lambda item: item[0].casefold()))

    @property
    def _active_program(self) -> dict[str, Any]:
        return self.sequencer.get("activeProgram") or {}


class PixelblazeClient:
    """One persistent websocket connection to a Pixelblaze."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        *,
        on_update: Callable[[set[str]], None] | None = None,
        on_disconnect: Callable[[], None] | None = None,
    ) -> None:
        """Initialize the client."""
        self.host = host
        self.state = PixelblazeState()
        self._session = session
        self._on_update = on_update
        self._on_disconnect = on_disconnect
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._reader: asyncio.Task[None] | None = None
        self._connect_lock = asyncio.Lock()
        self._waiters: dict[str, list[asyncio.Future[Any]]] = {}
        self._program_list = bytearray()

    @property
    def connected(self) -> bool:
        """Return whether the websocket is open."""
        return self._ws is not None and not self._ws.closed

    async def connect(self) -> None:
        """Open the websocket if it is not open."""
        async with self._connect_lock:
            if self.connected:
                return
            try:
                async with asyncio.timeout(CONNECT_TIMEOUT):
                    ws = await self._session.ws_connect(
                        f"ws://{self.host}:{WEBSOCKET_PORT}", max_msg_size=0
                    )
            except (aiohttp.ClientError, TimeoutError, OSError, ValueError) as err:
                raise PixelblazeError(
                    f"Cannot connect to Pixelblaze at {self.host}: {err!r}"
                ) from err
            # Preview frames are sent for every rendered frame unless turned off.
            try:
                await ws.send_str('{"sendUpdates":false}')
            except (aiohttp.ClientError, OSError) as err:
                raise PixelblazeError(f"Lost connection to {self.host}") from err
            self._ws = ws
            self._reader = asyncio.create_task(self._read(ws))

    async def close(self) -> None:
        """Close the websocket without reporting a disconnect."""
        ws, self._ws = self._ws, None
        reader, self._reader = self._reader, None
        if reader:
            reader.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await reader
        if ws:
            await ws.close()
        self._fail_waiters()

    async def send(self, *commands: dict[str, Any]) -> None:
        """Send commands, in order."""
        if not self.connected:
            await self.connect()
        if (ws := self._ws) is None:
            raise PixelblazeError(f"Lost connection to {self.host}")
        try:
            for command in commands:
                await ws.send_str(json.dumps(command, separators=(",", ":")))
        except (aiohttp.ClientError, OSError) as err:
            raise PixelblazeError(f"Lost connection to {self.host}") from err

    async def request(self, command: dict[str, Any], reply_key: str) -> Any:
        """Send a command and wait for the next frame that has reply_key."""
        await self.connect()
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        self._waiters.setdefault(reply_key, []).append(future)
        try:
            await self.send(command)
            async with asyncio.timeout(REPLY_TIMEOUT):
                return await future
        except TimeoutError as err:
            raise PixelblazeError(f"No answer from {self.host}") from err
        finally:
            if future in (waiting := self._waiters.get(reply_key, [])):
                waiting.remove(future)

    async def refresh(self) -> None:
        """Read the settings and what is playing."""
        # The device answers with the settings, then with the active program.
        reply = "activeProgram" if not self.state.sequencer else "pixelCount"
        await self.request({"getConfig": True}, reply)
        if not self.state.config:
            await self.request({"getConfig": True}, "pixelCount")

    async def refresh_patterns(self) -> None:
        """Read the list of saved patterns."""
        await self.request({"listPrograms": True}, KEY_PATTERNS)

    async def set_brightness(self, brightness: float) -> None:
        """Set the brightness slider. Not saved, to spare the flash memory."""
        brightness = round(min(1.0, max(0.0, brightness)), 4)
        await self.send({"brightness": brightness, "save": False})
        self._merge_config({"brightness": brightness})

    async def set_power(self, on: bool) -> None:
        """Turn the output on or off (firmware v4 and later)."""
        await self.send({"power": int(on)})
        self._merge_config({"power": int(on)})

    async def set_setting(self, key: str, value: float) -> None:
        """Change a device setting and save it."""
        await self.send({key: value, "save": True})
        self._merge_config({key: value})

    async def set_pattern(self, pattern_id: str) -> None:
        """Switch to a saved pattern and wait until it is running."""
        await self.request(
            {"activeProgramId": pattern_id, "save": False}, "activeProgram"
        )

    async def set_controls(
        self, controls: dict[str, Any], *, save: bool = False
    ) -> None:
        """Change UI controls of the running pattern."""
        await self.send({"setControls": controls, "save": save})
        if program := self.state.sequencer.get("activeProgram"):
            known = program.get("controls") or {}
            program["controls"] = known | {
                key: value for key, value in controls.items() if key in known
            }
        self._notify({"activeProgram"})

    async def set_sequencer_mode(self, mode: int) -> None:
        """Select the sequencer mode, and run it unless the mode is off."""
        running = mode != 0
        await self.send(
            {"sequencerMode": mode, "save": False}, {"runSequencer": running}
        )
        self.state.sequencer |= {"sequencerMode": mode, "runSequencer": running}
        self._notify({"activeProgram"})

    async def set_sequencer_running(self, running: bool) -> None:
        """Play or pause the sequencer."""
        await self.send({"runSequencer": running})
        self.state.sequencer["runSequencer"] = running
        self._notify({"activeProgram"})

    async def next_pattern(self) -> None:
        """Skip to the next pattern of the sequencer."""
        await self.send({"nextProgram": True, "save": False})

    async def get_variables(self) -> dict[str, Any]:
        """Return the exported variables of the running pattern."""
        reply = await self.request({"getVars": True}, "vars")
        return reply["vars"] or {}

    async def set_variables(self, variables: dict[str, Any]) -> None:
        """Set exported variables of the running pattern."""
        await self.send({"setVars": variables})

    async def _read(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        try:
            async for message in ws:
                try:
                    if message.type is aiohttp.WSMsgType.TEXT:
                        self._handle_text(message.data)
                    elif message.type is aiohttp.WSMsgType.BINARY:
                        self._handle_binary(message.data)
                except Exception:  # noqa: BLE001 - one bad frame must not end the connection
                    LOGGER.debug("Ignored a frame from %s", self.host, exc_info=True)
        finally:
            if self._ws is ws:
                self._ws = None
                self._fail_waiters()
                if self._on_disconnect:
                    self._on_disconnect()

    def _handle_text(self, text: str) -> None:
        message = json.loads(text)
        if not isinstance(message, dict):
            return
        if "fps" in message:
            self.state.stats = message
        if "activeProgram" in message:
            self.state.sequencer |= message
        elif "pixelCount" in message:
            self.state.config = message
        else:
            self.state.config |= {
                key: message[key] for key in ("brightness", "power") if key in message
            }
        for key in message:
            self._resolve(key, message)
        self._notify(set(message))

    def _handle_binary(self, frame: bytes) -> None:
        if len(frame) < 2 or frame[0] != FRAME_PROGRAM_LIST:
            return
        if frame[1] & FLAG_FIRST:
            self._program_list.clear()
        self._program_list += frame[2:]
        if not frame[1] & FLAG_LAST:
            return
        patterns = {}
        for line in self._program_list.decode("utf-8", "replace").splitlines():
            pattern_id, tab, name = line.partition("\t")
            if tab and pattern_id:
                patterns[pattern_id] = name
        self.state.patterns = patterns
        self._resolve(KEY_PATTERNS, patterns)
        self._notify({KEY_PATTERNS})

    def _merge_config(self, changes: dict[str, Any]) -> None:
        self.state.config |= changes
        self._notify(set(changes))

    def _notify(self, keys: set[str]) -> None:
        if self._on_update:
            self._on_update(keys)

    def _resolve(self, key: str, value: Any) -> None:
        for future in self._waiters.pop(key, []):
            if not future.done():
                future.set_result(value)

    def _fail_waiters(self) -> None:
        waiters, self._waiters = self._waiters, {}
        for futures in waiters.values():
            for future in futures:
                if not future.done():
                    future.set_exception(PixelblazeError("Connection closed"))
