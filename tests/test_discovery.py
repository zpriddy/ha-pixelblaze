"""Tests for the UDP discovery packets."""

import struct

from custom_components.pixelblaze.discovery import PROBE_ID, _BeaconProtocol


def test_packets() -> None:
    protocol = _BeaconProtocol()
    protocol.datagram_received(struct.pack("<LLL", 42, 0xC0FFEE, 1), ("10.0.0.1", 1889))
    protocol.datagram_received(
        struct.pack("<LLLLL", 43, 7, 1, PROBE_ID, 1), ("10.0.0.2", 1889)
    )
    protocol.datagram_received(struct.pack("<LLL", 42, PROBE_ID, 1), ("10.0.0.3", 1889))
    protocol.datagram_received(struct.pack("<LLL", 99, 7, 1), ("10.0.0.4", 1889))
    protocol.datagram_received(b"short", ("10.0.0.5", 1889))
    assert protocol.found == {"10.0.0.1": "00c0ffee", "10.0.0.2": "00000007"}
