"""The warp core's text protocol (firmware v9), with no Home Assistant dependency.

Commands sit between < and >. After every command the core answers with one line:
    =Power,Warp,Hue,Saturation,Brightness,Pattern      e.g. =1,2,160,255,160,1
Other lines are messages for people and are ignored. See docs/protocol.md.
"""

from __future__ import annotations

from dataclasses import dataclass

PATTERNS: dict[int, str] = {
    1: "Standard",
    2: "Breach",
    3: "Rainbow",
    4: "Fade",
    5: "Slow Fade",
    6: "Red Alert",
    7: "Engage",
    8: "Idle",
}

QUERY = "<Q>"
POWER_OFF = "<P0>"

# BLE writes to the HM-10 carry at most this many bytes.
CHUNK_SIZE = 20


@dataclass(frozen=True)
class WarpCoreState:
    """The settings the core reports in its status line."""

    power: bool
    warp: int
    hue: int
    saturation: int
    brightness: int
    pattern: int

    @property
    def pattern_name(self) -> str | None:
        """Name of the pattern, if the firmware reported a known one."""
        return PATTERNS.get(self.pattern)


def parse_status(line: str) -> WarpCoreState | None:
    """Read a status line; None if the line is not one."""
    if not line.startswith("="):
        return None
    parts = line[1:].strip().split(",")
    if len(parts) != 6:
        return None
    try:
        power, warp, hue, saturation, brightness, pattern = (int(p) for p in parts)
    except ValueError:
        return None
    if power not in (0, 1) or not all(0 <= v <= 255 for v in (warp, hue, saturation, brightness, pattern)):
        return None
    return WarpCoreState(bool(power), warp, hue, saturation, brightness, pattern)


def _check(name: str, value: int | None, low: int, high: int) -> str:
    if value is None:
        return ""
    if not low <= value <= high:
        raise ValueError(f"{name} must be {low}-{high}, not {value}")
    return str(value)


def full_command(
    *,
    warp: int | None = None,
    hue: int | None = None,
    saturation: int | None = None,
    brightness: int | None = None,
    pattern: int | None = None,
    power: bool | None = None,
) -> str:
    """One command that sets the given values and leaves the others as they are.

    Empty fields keep their value on the core, e.g. <,96,,,,1>. The longest command,
    <9,255,255,255,8,1>, is 19 bytes, so every command fits one BLE write.
    """
    fields = [
        _check("warp", warp, 1, 9),
        _check("hue", hue, 0, 255),
        _check("saturation", saturation, 0, 255),
        _check("brightness", brightness, 1, 255),
        _check("pattern", pattern, 1, len(PATTERNS)),
        "" if power is None else ("1" if power else "0"),
    ]
    return "<" + ",".join(fields) + ">"


def warp_command(warp: int) -> str:
    """Command that sets only the warp factor."""
    return f"<W{_check('warp', warp, 1, 9)}>"


def chunks(command: str) -> list[bytes]:
    """The command as BLE writes of at most CHUNK_SIZE bytes."""
    data = command.encode("ascii")
    return [data[i : i + CHUNK_SIZE] for i in range(0, len(data), CHUNK_SIZE)]


class LineBuffer:
    """Collects notification bytes (at most 20 per notification) into lines."""

    MAX = 512  # a line longer than this is noise; drop it

    def __init__(self) -> None:
        self._buf = b""

    def feed(self, data: bytes) -> list[str]:
        """Add received bytes; return the lines they complete."""
        self._buf += data
        *lines, self._buf = self._buf.split(b"\n")
        if len(self._buf) > self.MAX:
            self._buf = b""
        return [line.decode("ascii", errors="replace").strip() for line in lines if line.strip()]
