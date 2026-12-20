#!/usr/bin/env python3
"""
Tests the warp core firmware (v9.1) through a USB serial adapter. macOS and Linux,
no extra packages needed.

    python3 tools/serial_test.py /dev/cu.usbserial-0001
    python3 tools/serial_test.py /dev/cu.usbserial-0001 --soak 30   # then watch it for 30 minutes

1. Checks that the firmware answers and is v9.
2. Sends every kind of command and checks the status line the core answers with.
   With the LED strip connected you can watch each step on the core (--pause sets how long).
3. Optional soak test: asks for the status every few seconds and reports if the core stops
   answering or restarts by itself.
At the end the core is set back to its power-up defaults.

Close the Arduino serial monitor first: only one program can use the port.
"""
import argparse
import os
import select
import sys
import termios
import time

DEFAULTS = "=1,2,160,255,160,1"


class Port:
    def __init__(self, path, baud):
        self.fd = os.open(path, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        cc = termios.tcgetattr(self.fd)[6]
        cc[termios.VMIN] = 0
        cc[termios.VTIME] = 0
        speed = getattr(termios, f"B{baud}")
        # raw 8N1
        termios.tcsetattr(self.fd, termios.TCSANOW, [
            0, 0, termios.CS8 | termios.CREAD | termios.CLOCAL, 0, speed, speed, cc])
        self.buf = b""
        self.log = []

    def write(self, text):
        os.write(self.fd, text.encode())

    def lines(self, timeout, until=None):
        """Collects lines for up to timeout seconds; stops early at a line starting with `until`."""
        end = time.time() + timeout
        out = []
        while True:
            while b"\n" in self.buf:
                raw, self.buf = self.buf.split(b"\n", 1)
                line = raw.decode(errors="replace").strip()
                if line:
                    out.append(line)
                    self.log.append(line)
                    if until and line.startswith(until):
                        return out
            left = end - time.time()
            if left <= 0:
                return out
            r, _, _ = select.select([self.fd], [], [], left)
            if r:
                try:
                    self.buf += os.read(self.fd, 256)
                except BlockingIOError:
                    pass

    def command(self, cmd, timeout=2.0):
        """Sends a command and returns (status line or None, all lines received)."""
        self.write(cmd)
        out = self.lines(timeout, until="=")
        status = out[-1] if out and out[-1].startswith("=") else None
        return status, out


def status_with(status, **changes):
    """The status line with some fields changed: power, warp, hue, sat, bri, pattern."""
    names = ["power", "warp", "hue", "sat", "bri", "pattern"]
    values = status[1:].split(",")
    for k, v in changes.items():
        values[names.index(k)] = str(v)
    return "=" + ",".join(values)


# (command, what it should do, expected status, whether an ERR line is expected)
def steps():
    s = DEFAULTS
    plan = []

    def add(cmd, what, err=False, **changes):
        nonlocal s
        s = status_with(s, **changes)
        plan.append((cmd, what, s, err))

    add("<D>", "restore defaults")
    add("<W5>", "warp 5", warp=5)
    add("<h96>", "hue 96 = green (lower case works)", hue=96)
    add("<S0>", "saturation 0 = white", sat=0)
    add("<S255>", "saturation back to full", sat=255)
    add("<B220>", "brightness 220", bri=220)
    add("<M6>", "pattern 6 Red Alert", pattern=6)
    add("<9,,,,>", "full command, only warp 9", warp=9)
    add("<,0,,,2>", "full command: hue 0 (red) and Breach", hue=0, pattern=2)
    add("<3,160,255,160,3>", "full v8 command: Rainbow", warp=3, hue=160, bri=160, pattern=3)
    add("<M4>", "pattern 4 Fade", pattern=4)
    add("<M5>", "pattern 5 Slow Fade", pattern=5)
    add("<W12>", "warp 12 is refused", err=True)
    add("<x>", "unknown command is refused", err=True)
    add("<P0>", "power off (fades out)", power=0)
    add("<T>", "toggle: power on with Engage spin-up", power=1)
    add("<M8>", "pattern 8 Idle", pattern=8)
    add("<B0>", "brightness 0 = power off", power=0)
    add("<M7>", "pattern 7 Engage (switches on, then Standard)", power=1, pattern=1)
    add("<D>", "restore defaults", power=1, warp=2, hue=160, sat=255, bri=160, pattern=1)
    add("<>", "empty command = status only")
    return plan


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port", help="serial port, e.g. /dev/cu.usbserial-0001")
    ap.add_argument("--baud", type=int, default=9600, help="serial speed (default 9600, as firmware v9.1)")
    ap.add_argument("--pause", type=float, default=2.0, help="seconds between commands (to watch the core)")
    ap.add_argument("--soak", type=float, default=0, help="minutes of soak test after the command test")
    ap.add_argument("--interval", type=float, default=5.0, help="seconds between status checks in the soak test")
    ap.add_argument("--verbose", action="store_true", help="print every line the core sends")
    a = ap.parse_args()

    try:
        port = Port(a.port, a.baud)
    except OSError as e:
        sys.exit(f"Cannot open {a.port}: {e.strerror}. Is the serial monitor still open?")

    failures = 0

    def report(ok, text, detail=""):
        nonlocal failures
        failures += 0 if ok else 1
        print(f"  {'PASS' if ok else 'FAIL'}  {text}" + (f"   ({detail})" if detail and (not ok or a.verbose) else ""))

    print(f"Port {a.port}, {a.baud} baud")
    port.lines(0.5)  # drop anything left over

    print("\n1. Firmware")
    port.write("?")
    out = port.lines(3.0, until="=")
    version = next((l for l in out if "Warpcore v" in l), None)
    if not out:
        print("  FAIL  no answer at all. Check: TX/RX crossed, GND connected, the baud rate, board powered.")
        sys.exit(1)
    report(version is not None and "v9" in version, "answers with the v9 help text", version or out[0])
    if version is None:
        print("  This does not look like v9. Is the new sketch uploaded?")
        sys.exit(1)

    print(f"\n2. Commands (pause {a.pause:g} s between them)")
    for cmd, what, expected, err in steps():
        status, out = port.command(cmd)
        errors = [l for l in out if l.startswith("ERR")]
        ok = status == expected and bool(errors) == err
        report(ok, f"{cmd:<20} {what}", f"got {status}, expected {expected}" + (f", lines {out}" if not ok else ""))
        if a.verbose:
            for l in out:
                print(f"          | {l}")
        time.sleep(a.pause)

    restarts = 0
    if a.soak > 0:
        print(f"\n3. Soak test: status every {a.interval:g} s for {a.soak:g} min (Ctrl+C stops it early)")
        start = time.time()
        checks = missed = 0
        try:
            while time.time() - start < a.soak * 60:
                status, out = port.command("<Q>")
                checks += 1
                if any("Warpcore v" in l for l in out):
                    restarts += 1
                    print(f"  {time.strftime('%H:%M:%S')}  the core RESTARTED by itself (help text appeared)")
                if status is None:
                    missed += 1
                    print(f"  {time.strftime('%H:%M:%S')}  no answer to <Q>  {out}")
                elif status != DEFAULTS:
                    print(f"  {time.strftime('%H:%M:%S')}  unexpected status {status}")
                if checks % 12 == 0:
                    print(f"  {time.strftime('%H:%M:%S')}  {checks} checks, {missed} missed, {restarts} restarts")
                # anything the core sends on its own in between (e.g. a restart) is caught here
                extra = port.lines(a.interval)
                if any("Warpcore v" in l for l in extra):
                    restarts += 1
                    print(f"  {time.strftime('%H:%M:%S')}  the core RESTARTED by itself (help text appeared)")
        except KeyboardInterrupt:
            print("  stopped")
        report(missed == 0 and restarts == 0, f"soak test: {checks} checks, {missed} missed, {restarts} restarts")

    port.command("<D>")
    print(f"\n{'All tests passed.' if failures == 0 else f'{failures} test(s) FAILED.'} The core is back on its defaults.")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
