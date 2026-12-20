"""The Warp Core integration: a warp core replica controlled over an HM-10 BLE module."""

from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.const import CONF_ADDRESS, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .coordinator import WarpCoreConfigEntry, WarpCoreCoordinator
from .device import WarpCoreDevice

PLATFORMS = [Platform.LIGHT, Platform.NUMBER]


async def async_setup_entry(hass: HomeAssistant, entry: WarpCoreConfigEntry) -> bool:
    """Set up the warp core from a config entry."""
    address: str = entry.data[CONF_ADDRESS]
    if bluetooth.async_ble_device_from_address(hass, address, connectable=True) is None:
        raise ConfigEntryNotReady(
            f"Warp core {address} is not in range, or a phone is connected to it"
        )
    device = WarpCoreDevice(
        entry.title,
        lambda: bluetooth.async_ble_device_from_address(hass, address, connectable=True),
    )
    coordinator = WarpCoreCoordinator(hass, entry, device)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WarpCoreConfigEntry) -> bool:
    """Unload the warp core and let go of its connection."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.device.disconnect()
    return unloaded
