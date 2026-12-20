"""Bluetooth connection to the warp core's HM-10.

The HM-10 accepts a single connection, so this class connects only to send a command,
waits for the core's status line, and disconnects again DISCONNECT_DELAY seconds after
the last command. In between, a phone can connect to the core.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging

from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak.exc import BleakError
from bleak_retry_connector import BleakClientWithServiceCache, establish_connection

from .const import CHAR_UUID, DISCONNECT_DELAY, REPLY_TIMEOUT
from .protocol import QUERY, LineBuffer, WarpCoreState, chunks, parse_status

_LOGGER = logging.getLogger(__name__)


class WarpCoreError(Exception):
    """The core could not be reached or did not answer."""


class WarpCoreDevice:
    """Sends commands to the core and keeps its last reported state."""

    def __init__(self, name: str, get_ble_device: Callable[[], BLEDevice | None]) -> None:
        """get_ble_device returns the core's current BLEDevice, or None when it is not seen."""
        self.name = name
        self._get_ble_device = get_ble_device
        self._client: BleakClient | None = None
        self._lock = asyncio.Lock()
        self._lines = LineBuffer()
        self._reply: asyncio.Future[WarpCoreState] | None = None
        self._disconnect_timer: asyncio.TimerHandle | None = None
        self.state: WarpCoreState | None = None

    async def query(self) -> WarpCoreState:
        """Ask the core for its state."""
        return await self.send(QUERY)

    async def send(self, command: str) -> WarpCoreState:
        """Send one command and return the state the core reports after it.

        Every command this integration sends sets absolute values, so it is safe to
        send again when the reply was lost: that happens once before giving up.
        """
        async with self._lock:
            self._cancel_disconnect()
            try:
                for attempt in (1, 2):
                    try:
                        return await self._send_once(command)
                    except TimeoutError:
                        _LOGGER.debug("%s: no reply to %s (attempt %d)", self.name, command, attempt)
                raise WarpCoreError(f"{self.name} did not answer {command}")
            finally:
                self._schedule_disconnect()

    async def disconnect(self) -> None:
        """Let go of the connection now."""
        self._cancel_disconnect()
        async with self._lock:
            await self._disconnect()

    async def _send_once(self, command: str) -> WarpCoreState:
        client = await self._connect()
        loop = asyncio.get_running_loop()
        self._reply = loop.create_future()
        try:
            for part in chunks(command):
                await client.write_gatt_char(CHAR_UUID, part, response=False)
            async with asyncio.timeout(REPLY_TIMEOUT):
                return await self._reply
        except BleakError as err:
            await self._disconnect()
            raise WarpCoreError(f"Lost the connection to {self.name}: {err}") from err
        finally:
            self._reply = None

    async def _connect(self) -> BleakClient:
        if self._client is not None and self._client.is_connected:
            return self._client
        ble_device = self._get_ble_device()
        if ble_device is None:
            raise WarpCoreError(
                f"{self.name} is not in range, or another device (such as a phone) is "
                "connected to it: it accepts only one connection at a time"
            )
        try:
            client = await establish_connection(
                BleakClientWithServiceCache,
                ble_device,
                self.name,
                disconnected_callback=self._on_disconnected,
                ble_device_callback=lambda: self._get_ble_device() or ble_device,
            )
            await client.start_notify(CHAR_UUID, self._on_notify)
        except (BleakError, TimeoutError) as err:
            raise WarpCoreError(f"Could not connect to {self.name}: {err}") from err
        self._lines = LineBuffer()
        self._client = client
        _LOGGER.debug("%s: connected", self.name)
        return client

    def _on_notify(self, _sender: object, data: bytearray) -> None:
        for line in self._lines.feed(bytes(data)):
            state = parse_status(line)
            if state is None:
                _LOGGER.debug("%s says: %s", self.name, line)
                continue
            self.state = state
            if self._reply is not None and not self._reply.done():
                self._reply.set_result(state)

    def _on_disconnected(self, _client: BleakClient) -> None:
        _LOGGER.debug("%s: disconnected", self.name)
        self._client = None

    def _schedule_disconnect(self) -> None:
        loop = asyncio.get_running_loop()
        self._disconnect_timer = loop.call_later(
            DISCONNECT_DELAY, lambda: loop.create_task(self.disconnect())
        )

    def _cancel_disconnect(self) -> None:
        if self._disconnect_timer is not None:
            self._disconnect_timer.cancel()
            self._disconnect_timer = None

    async def _disconnect(self) -> None:
        client, self._client = self._client, None
        if client is not None and client.is_connected:
            try:
                await client.disconnect()
            except BleakError as err:
                _LOGGER.debug("%s: error while disconnecting: %s", self.name, err)
            _LOGGER.debug("%s: let go of the connection", self.name)
