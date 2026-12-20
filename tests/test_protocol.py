"""The protocol helpers, without Home Assistant."""

import pytest

from custom_components.warpcore.protocol import (
    LineBuffer,
    WarpCoreState,
    chunks,
    full_command,
    parse_status,
    warp_command,
)


def test_parse_status():
    assert parse_status("=1,2,160,255,160,1") == WarpCoreState(True, 2, 160, 255, 160, 1)
    assert parse_status("=0,9,0,0,1,8").power is False
    assert parse_status("=1,2,160,255,160,1").pattern_name == "Standard"


@pytest.mark.parametrize(
    "line",
    ["Warp Factor Set To 5", "=1,2,160,255,160", "=1,2,x,255,160,1", "=2,2,160,255,160,1", "=1,2,300,255,160,1", ""],
)
def test_parse_status_rejects(line):
    assert parse_status(line) is None


def test_full_command():
    assert full_command() == "<,,,,,>"
    assert full_command(hue=96, power=True) == "<,96,,,,1>"
    assert full_command(warp=9, hue=255, saturation=255, brightness=255, pattern=8, power=True) == "<9,255,255,255,8,1>"
    assert len(full_command(warp=9, hue=255, saturation=255, brightness=255, pattern=8, power=True)) <= 20
    with pytest.raises(ValueError):
        full_command(warp=10)
    with pytest.raises(ValueError):
        full_command(brightness=0)


def test_warp_command():
    assert warp_command(7) == "<W7>"
    with pytest.raises(ValueError):
        warp_command(0)


def test_chunks():
    assert chunks("<Q>") == [b"<Q>"]
    assert [len(c) for c in chunks("x" * 45)] == [20, 20, 5]


def test_line_buffer_joins_notifications():
    buf = LineBuffer()
    assert buf.feed(b"Warp Factor Set To") == []
    assert buf.feed(b" 5\r\n=1,5,160,255,1") == ["Warp Factor Set To 5"]
    assert buf.feed(b"60,1\r\n") == ["=1,5,160,255,160,1"]
    assert buf.feed(b"\r\n\r\n") == []
