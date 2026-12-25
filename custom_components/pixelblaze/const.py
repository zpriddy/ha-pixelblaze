"""Constants for the Pixelblaze integration."""

from datetime import timedelta
import logging

DOMAIN = "pixelblaze"
LOGGER = logging.getLogger(__package__)

WEBSOCKET_PORT = 81
BEACON_PORT = 1889

CONF_PATTERN_CONTROLS = "pattern_controls"

# The device pushes pattern changes, but is not documented to push every
# brightness or control change made elsewhere, so the settings are re-read too.
SCAN_INTERVAL = timedelta(seconds=60)
RETRY_INTERVAL = timedelta(seconds=10)
PATTERN_LIST_INTERVAL = timedelta(minutes=10)
STATS_INTERVAL = timedelta(seconds=60)

# Used only when turning on a light whose previous brightness is unknown. Low on
# purpose: going straight to full can overload a marginal LED power supply.
DEFAULT_BRIGHTNESS = 0.2

SEQUENCER_MODES = {"off": 0, "shuffle": 1, "playlist": 2}
