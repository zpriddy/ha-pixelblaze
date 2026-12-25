"""A stand-in for a Pixelblaze that speaks its websocket protocol."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from aiohttp import WSMsgType, web

RAINBOW = "aaaaaaaaaaaaaaaaa"
SPARKLE = "bbbbbbbbbbbbbbbbb"
SPARKLE_2 = "ccccccccccccccccc"


class FakePixelblaze:
    """Answers commands and records them."""

    def __init__(self, *, power: bool = True) -> None:
        self.config: dict[str, Any] = {
            "name": "Curtain",
            "pixelCount": 1040,
            "brightness": 0.3,
            "maxBrightness": 40,
            "sequenceTimer": 15,
            "transitionDuration": 0.5,
            "ver": "4.0" if power else "3.66",
        }
        if power:
            self.config["power"] = 1
        self.patterns = {
            RAINBOW: ("Rainbow", {}),
            SPARKLE: (
                "Sparkle",
                {
                    "sliderMySpeed": 0.5,
                    "hsvPickerColor": [0.5, 1, 0.8],
                    "rgbPickerEdge": [1, 0, 0],
                    "toggleMirror": 0,
                    "inputNumberCount": 12,
                    "triggerFire": 0,
                },
            ),
            SPARKLE_2: ("Sparkle", {}),
        }
        self.active = RAINBOW
        self.sequencer = {"sequencerMode": 0, "runSequencer": False}
        self.vars = {"speed": 0.25, "list": [1, 2]}
        self.received: list[dict[str, Any]] = []
        self.clients: set[web.WebSocketResponse] = set()
        self.mute = False
        self._runner: web.AppRunner | None = None
        self.port = 0

    async def start(self, host: str = "127.0.0.1", port: int = 0) -> None:
        app = web.Application()
        app.router.add_get("/", self._handle)
        self._runner = web.AppRunner(app, shutdown_timeout=0.1)
        await self._runner.setup()
        site = web.TCPSite(self._runner, host, port)
        await site.start()
        self.port = site._server.sockets[0].getsockname()[1]

    async def stop(self) -> None:
        await self.drop()
        if self._runner:
            await self._runner.cleanup()
            self._runner = None

    async def drop(self) -> None:
        for client in list(self.clients):
            await client.close()

    async def push(self, message: dict[str, Any]) -> None:
        for client in list(self.clients):
            await client.send_json(message)

    def program(self) -> dict[str, Any]:
        name, controls = self.patterns[self.active]
        return {
            "activeProgram": {
                "name": name,
                "activeProgramId": self.active,
                "controls": controls,
            },
            **self.sequencer,
        }

    def sent(self, key: str) -> list[Any]:
        return [message[key] for message in self.received if key in message]

    async def _handle(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self.clients.add(ws)
        try:
            async for message in ws:
                if message.type is WSMsgType.TEXT:
                    await self._command(ws, json.loads(message.data))
        finally:
            self.clients.discard(ws)
        return ws

    async def _command(self, ws: web.WebSocketResponse, msg: dict[str, Any]) -> None:
        self.received.append(msg)
        if self.mute:
            return
        for key in self.config:
            if key in msg:
                self.config[key] = msg[key]
        for key in self.sequencer:
            if key in msg:
                self.sequencer[key] = msg[key]
        if "getConfig" in msg:
            await ws.send_json({"fps": 41.96, "uptime": 1})
            await ws.send_json(self.config)
            await ws.send_bytes(b"\x09\x05\x05")
            await ws.send_json(self.program())
        if "listPrograms" in msg:
            data = "".join(f"{i}\t{n}\n" for i, (n, _) in self.patterns.items())
            raw = data.encode()
            await ws.send_bytes(b"\x07\x01" + raw[:25])
            await ws.send_bytes(b"\x07\x02" + raw[25:40])
            await ws.send_bytes(b"\x07\x04" + raw[40:])
        if "activeProgramId" in msg:
            self.active = msg["activeProgramId"]
            await asyncio.sleep(0)
            await self.push(self.program())
        if "setControls" in msg:
            self.patterns[self.active][1].update(msg["setControls"])
            await ws.send_json({"ack": 1})
        if "getVars" in msg:
            await ws.send_json({"vars": self.vars})
        if "setVars" in msg:
            self.vars.update(msg["setVars"])


async def main() -> None:
    fake = FakePixelblaze()
    await fake.start("0.0.0.0", 81)
    await asyncio.Event().wait()


if __name__ == "__main__":
    asyncio.run(main())
