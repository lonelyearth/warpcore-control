"""Constants for the Warp Core integration."""

from datetime import timedelta

DOMAIN = "warpcore"

# The HM-10 bridges its serial port to this service and characteristic.
SERVICE_UUID = "0000ffe0-0000-1000-8000-00805f9b34fb"
CHAR_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb"

# The HM-10 accepts one connection at a time. Home Assistant lets go of it this long
# after its last command, so a phone can connect in between.
DISCONNECT_DELAY = 10.0

# How often Home Assistant asks the core for its state, to notice changes made from a phone.
UPDATE_INTERVAL = timedelta(minutes=5)

# How long to wait for the core's status line after a command.
REPLY_TIMEOUT = 3.0
