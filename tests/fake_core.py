"""A stand-in for the warp core behind its HM-10: speaks the firmware v9 protocol over a
fake BleakClient and sends its replies in notifications of at most 20 bytes."""

from __future__ import annotations

import asyncio
from collections.abc import Callable

from custom_components.warpcore.const import CHAR_UUID

DEFAULTS = {"power": 1, "warp": 2, "hue": 160, "sat": 255, "bri": 160, "pattern": 1}
LIMITS = {"warp": (1, 9), "hue": (0, 255), "sat": (0, 255), "bri": (0, 255), "pattern": (1, 8), "power": (0, 1)}
LETTERS = {"W": "warp", "H": "hue", "S": "sat", "B": "bri", "M": "pattern", "P": "power"}


class FakeCore:
    """The firmware's command handling, enough for the integration's tests."""

    def __init__(self) -> None:
        self.state = dict(DEFAULTS)
        self.commands: list[str] = []
        self.ignore_next = 0  # swallow this many commands without a reply

    def handle(self, command: str) -> list[str]:
        self.commands.append(command)
        if self.ignore_next:
            self.ignore_next -= 1
            return []
        body = command.strip("<>").strip()
        out = []
        if body[:1].isalpha():
            key = LETTERS.get(body[0].upper())
            if key and body[1:].isdigit():
                out += self._set(key, int(body[1:]))
            elif body[0].upper() != "Q":
                out.append("ERR unknown command, send ? for help")
        else:
            fields = body.split(",") if body else []
            for key, raw in zip(["warp", "hue", "sat", "bri", "pattern", "power"], fields):
                if raw.strip():
                    out += self._set(key, int(raw))
        s = self.state
        out.append(f"={s['power']},{s['warp']},{s['hue']},{s['sat']},{s['bri']},{s['pattern']}")
        return out

    def _set(self, key: str, value: int) -> list[str]:
        low, high = LIMITS[key]
        if key == "bri" and value == 0:
            key, value = "power", 0
        if not low <= value <= high:
            return [f"ERR {key} out of range"]
        if key == "pattern" and value == 7:  # Engage: switches on, then runs Standard
            self.state["power"], value = 1, 1
        self.state[key] = value
        return [f"{key} set to {value}"]


class FakeClient:
    """Enough of BleakClient for WarpCoreDevice."""

    def __init__(self, core: FakeCore, on_disconnect: Callable | None) -> None:
        self.core = core
        self.is_connected = True
        self._notify: Callable | None = None
        self._on_disconnect = on_disconnect
        self._pending = ""

    async def start_notify(self, uuid: str, callback: Callable) -> None:
        assert uuid == CHAR_UUID
        self._notify = callback

    async def write_gatt_char(self, uuid: str, data: bytes, response: bool = False) -> None:
        assert uuid == CHAR_UUID and len(data) <= 20 and not response
        self._pending += data.decode()
        while "<" in self._pending and ">" in self._pending:
            start = self._pending.index("<")
            end = self._pending.index(">", start)
            command, self._pending = self._pending[start : end + 1], self._pending[end + 1 :]
            reply = "".join(line + "\r\n" for line in self.core.handle(command)).encode()
            # the HM-10 forwards the serial data in pieces of up to 20 bytes
            for i in range(0, len(reply), 20):
                asyncio.get_running_loop().call_soon(self._notify, None, bytearray(reply[i : i + 20]))

    async def disconnect(self) -> bool:
        self.is_connected = False
        if self._on_disconnect:
            self._on_disconnect(self)
        return True
