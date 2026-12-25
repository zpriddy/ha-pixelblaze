"""Find Pixelblazes on the local network over UDP.

A Pixelblaze broadcasts a beacon every second, and answers a beacon it hears
with a time sync packet. Both packets carry its chip id, which the websocket API
is not documented to report and which, unlike the address, never changes.
"""

from __future__ import annotations

import asyncio
import socket
import struct
import time

from homeassistant.components import network
from homeassistant.core import HomeAssistant

from .const import BEACON_PORT, LOGGER

PACKET_BEACON = 42
PACKET_TIMESYNC = 43
LISTEN_SECONDS = 2.5
# Sent as our own id, so that our looped back broadcast can be told apart.
PROBE_ID = 0x48415042


class _BeaconProtocol(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.found: dict[str, str] = {}

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        if len(data) < 12:
            return
        packet_type, chip_id = struct.unpack_from("<LL", data)
        if packet_type in (PACKET_BEACON, PACKET_TIMESYNC) and chip_id != PROBE_ID:
            self.found[addr[0]] = f"{chip_id:08x}"


def _open_socket() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setblocking(False)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        if hasattr(socket, "SO_REUSEPORT"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
        sock.bind(("0.0.0.0", BEACON_PORT))
    except OSError:
        sock.close()
        raise
    return sock


async def async_discover(hass: HomeAssistant) -> dict[str, str]:
    """Return the chip id of each device that answered, by address.

    Other software that speaks the protocol, such as Firestorm, can be in the
    result, so callers still have to connect to an address before trusting it.
    """
    protocol = _BeaconProtocol()
    try:
        transport, _ = await hass.loop.create_datagram_endpoint(
            lambda: protocol, sock=_open_socket()
        )
    except OSError as err:
        LOGGER.debug("Cannot listen on UDP port %s: %s", BEACON_PORT, err)
        return {}
    try:
        probe = struct.pack(
            "<LLL", PACKET_BEACON, PROBE_ID, int(time.time() * 1000) & 0xFFFFFFFF
        )
        for address in await network.async_get_ipv4_broadcast_addresses(hass):
            transport.sendto(probe, (str(address), BEACON_PORT))
        await asyncio.sleep(LISTEN_SECONDS)
    finally:
        transport.close()
    return protocol.found
