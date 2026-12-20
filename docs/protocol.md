# Warp core control protocol (firmware v9.1)

The Arduino reads text commands from its serial port. An HM-10 module on that port
bridges it to Bluetooth Low Energy, so the same commands work from a USB serial monitor,
from Home Assistant and from a phone.

## Transport

| | |
|---|---|
| Serial | 9600 baud, 8N1 (the HM-10 must be set to the same speed: `AT+BAUD0`, its factory setting) |
| BLE service | `0000ffe0-0000-1000-8000-00805f9b34fb` |
| BLE characteristic | `0000ffe1-0000-1000-8000-00805f9b34fb` (write without response, notify) |
| Connections | **one at a time**: the HM-10 accepts a single central. Connect, send, disconnect. |

- Write at most 20 bytes per BLE write. Every command fits.
- Replies arrive as notifications of at most 20 bytes each. A line can be split across
  notifications: collect the bytes and split on `\r\n`.
- Lines that do not start with `=` are messages for people. Programs can ignore them.

## Commands

A command sits between `<` and `>`. Spaces are allowed; letters can be lower case.
A `<` in the middle of a command starts a new one, so a garbled command is dropped.

| Command | Meaning | Range |
|---|---|---|
| `<W5>` | warp factor (pulse speed) | 1–9 |
| `<H96>` | hue | 0–255: 0 red, 32 orange, 64 yellow, 96 green, 128 aqua, 160 blue, 192 purple, 224 pink |
| `<S255>` | saturation | 0–255 (0 = white) |
| `<B160>` | brightness | 1–255; `<B0>` switches the core off |
| `<M3>` | pattern | 1–8, see below |
| `<P0>` `<P1>` | power off (fade out) / on (Engage spin-up) | |
| `<T>` | toggle power | |
| `<Q>` or `<>` | report status only | |
| `<D>` | restore the power-up defaults | |
| `<V0>` `<V1>` | verbose messages off / on (on at power-up) | |
| `?` or `<?>` | help text and current settings | |

### Full command (the v8 format)

`<Warp,Hue,Saturation,Brightness,Pattern>`, for example `<2,160,255,160,1>`.

- Empty fields keep their value: `<5,,,,>` changes only the warp factor, `<,0,,,6>`
  sets red and Red Alert.
- An optional sixth field sets power: `<,,,,,0>` switches off.
- Pattern and power apply first, then the other fields, so `<9,0,255,255,2>` starts Breach
  with exactly those values. (v8 reset everything to the defaults when the pattern changed.)

## Status line

After every command, including one that was refused, the core sends:

```
=Power,Warp,Hue,Saturation,Brightness,Pattern
=1,2,160,255,160,1
```

These are the **set** values. Breach and the hue-cycling patterns animate the colour and
speed on the core, but the status keeps the values you set. Patterns that animate the hue
start again from the set hue when the pattern or hue changes.

Errors are reported as `ERR ...` lines, followed by the unchanged status.

## Patterns

| # | Name | What it does |
|---|---|---|
| 1 | Standard | pulses run from both ends into the reaction chamber |
| 2 | Breach | the chamber shifts towards red, the pulses follow and speed up, then it starts again |
| 3 | Rainbow | hue cycles quickly |
| 4 | Fade | hue moves on with each pulse step |
| 5 | Slow Fade | hue moves on with each full pulse |
| 6 | Red Alert | red core; the whole column pulses once a second |
| 7 | Engage | one-off start-up: the core fades in and spins up to the set warp factor in about 4 s, then runs Standard (the status reports pattern 1) |
| 8 | Idle | no pulses: the constrictors glow and breathe slowly |

## Power-up

Exactly as v8: the core starts lit, Standard pattern, warp 2, hue 160, saturation 255,
brightness 160, and prints the help text. Nothing is stored between power cycles.

## Suggested client behaviour

1. Connect, subscribe to notifications, send `<Q>` and read the `=` line.
2. Send changes as single-field commands (`<W7>`), or as one full command for several fields.
3. Disconnect when idle, so the other client (Home Assistant or the phone) can connect.
