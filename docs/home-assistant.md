# Home Assistant

The `custom_components/warpcore` integration talks to the core directly over Bluetooth, through
the Bluetooth adapter of the Home Assistant machine (the Raspberry Pi 5's built-in one is fine
at a few metres). No cloud and no extra hardware are needed.

## What you get

One device, **Warpcore**, with:

| Entity | What |
|---|---|
| `light.warpcore` | on/off, brightness, colour (hue and saturation), and the patterns as effects: Standard, Breach, Rainbow, Fade, Slow Fade, Red Alert, Engage, Idle |
| `number.warpcore_warp_factor` | warp factor 1–9 |

Turning the light on with the Engage effect runs the start-up sequence. When that finishes,
the core goes on with Standard.

## Sharing the core with a phone

The HM-10 takes **one connection at a time**. Home Assistant only connects when it needs to:
- to send a command;
- to read the state, every 5 minutes.

It lets go of the connection 10 seconds after the last command. So:
- The phone (LCARS panel, nRF Connect) can connect whenever Home Assistant is idle.
- While a phone holds the connection, Home Assistant can't reach the core. Its entities show
  **unavailable**, and commands from Home Assistant fail with a message saying so.
- When the phone disconnects, Home Assistant picks up the state at its next read, including
  anything the phone changed.

## Installing (without HACS)

1. Install the **Samba share** add-on: Settings → Add-ons → Add-on store. Set a password in its
   Configuration tab and start it.
2. On the Mac, choose Finder → Go → Connect to Server, enter `smb://homeassistant.local`, and
   open the `config` share.
3. Create a folder `custom_components` there if there isn't one. Copy this repository's
   `custom_components/warpcore` folder into it, giving `config/custom_components/warpcore/`
   with `manifest.json` etc. directly inside.
4. Restart Home Assistant: Settings → System → power icon (top right) → Restart Home Assistant.
5. Settings → Devices & services. Home Assistant should list the **Warpcore** it found under
   *Discovered*: click **Add**. If it doesn't, click **Add integration** and search for
   **Warp Core**.
   - Make sure no phone is connected to the core at that moment: the HM-10 doesn't advertise
     while connected.

To update, copy the folder again and restart.

The repository also has a `hacs.json`, so HACS (from Home Assistant 2026.11 on: the built-in
**Marketplace**, Settings → Marketplace) can install and update the integration as a custom
repository. That only works while the repository is **public**: HACS and the Marketplace can't
read private GitHub repositories at all. While it stays private, install it by copying, as above.

## Examples

```yaml
# Red alert
action: light.turn_on
target:
  entity_id: light.warpcore
data:
  effect: Red Alert

# Warp 7 in blue
action: light.turn_on
target:
  entity_id: light.warpcore
data:
  hs_color: [225, 100]
---
action: number.set_value
target:
  entity_id: number.warpcore_warp_factor
data:
  value: 7
```

## Tests

```
pip install pytest-homeassistant-custom-component
pytest
```

The tests run the integration against a fake core that speaks the firmware's protocol
(`tests/fake_core.py`).
