# Warp core control

Control for a 3D-printed warp core replica: an Arduino Pro Mini (5 V, 16 MHz) drives a strip
of 72 WS2812B LEDs on pin 3 (39 above the reaction chamber, 4 in it, 29 below, ten per ring) and takes commands at 9600 baud over an HM-10 Bluetooth Low
Energy module.

| Folder | What |
|---|---|
| `firmware/Warpcore_9/` | current Arduino sketch |
| `firmware/Warpcore_8/` | the previous sketch, kept for reference |
| `firmware/LedRuler/` | lights the strip in coloured groups of ten, to count the core's LED layout |
| `firmware/test/` | runs the sketches on a PC to compare v8 and v9 frame by frame |
| `custom_components/warpcore/` | Home Assistant integration, see [docs/home-assistant.md](docs/home-assistant.md) |
| `tests/` | tests for the Home Assistant integration |
| `docs/protocol.md` | the command protocol, for anything that talks to the core |

## Firmware v9.1

v9.1 drives a WS2812B strip (three wires: 5V, GND, data on pin 3) at 9600 baud, which is
what this core has. The v8 sketch was set up for a WS2801 strip (four wires) at 115200;
`STRIP_WS2801` at the top of the sketch still selects that.

Starts exactly like v8: lit, Standard pattern, warp 2, blue (160), saturation 255,
brightness 160. The v8 command `<2,160,255,160,1>` still works.

**New**
- Power off and on: `<P0>` fades the core out, `<P1>` brings it back with a spin-up. `<T>` toggles.
- Single settings: `<W5>`, `<H96>`, `<S255>`, `<B160>`, `<M3>`; empty fields in the full
  command keep their value (`<5,,,,>`).
- A status line after every command (`=1,2,160,255,160,1`), for Home Assistant and apps.
- Three patterns: 6 Red Alert, 7 Engage (start-up sequence), 8 Idle (slow glow).
- Warp changes ramp smoothly instead of jumping.
- Saturation 0 (white) and hue 0 (red) are accepted.
- Commands are handled between animation frames instead of once per pulse step.

**Fixed**
- Changing the pattern reset warp, hue and the rest to the defaults, and then often did not
  actually apply them (the warp factor and hue stayed where Breach had left them).
- A command with fewer than five fields (`<5>`) read past the end of the input.
- Breach divided by zero for hues above 246.
- At the hue wrap-around, the reaction chamber ran one step ahead of the pulses, and red (0)
  was skipped.
- Values over 255 wrapped round (hue 300 became 44); they are now refused.
- A `?` inside a command printed the help.
- Brightness was reported as changed on every command.

The animation is unchanged: in the PC test, Standard, Breach and Slow Fade draw the same
frames as v8, and Rainbow and Fade differ only at the hue wrap-around fixed above.

## Uploading

1. Open `firmware/Warpcore_9/Warpcore_9.ino` in the Arduino IDE, with the FastLED library
   installed. For a WS2801 strip, use **FastLED 3.10.3**: 3.10.4 and later send WS2801 data to
   pins 11/13 on AVR boards instead of pins 3/9, and the sketch refuses to compile with them.
   The WS2812B strip works with any recent version.
2. The HM-10 shares the Arduino's serial pins (0 and 1) with USB. If the upload fails,
   disconnect the wire from the HM-10's TX to the Arduino's RX (pin 0) while uploading.
3. Open the serial monitor at 9600 baud and send `?` to check.
4. The HM-10 must run at the same speed: send it `AT+BAUD0` (9600) and `AT+RESET`.

## PC test

```
firmware/test/compare.sh firmware/Warpcore_8/Warpcore_8.ino
```

Needs `g++` and `python3`.
