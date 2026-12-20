"""Keeps the core's state for the entities."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, UPDATE_INTERVAL
from .device import WarpCoreDevice, WarpCoreError
from .protocol import WarpCoreState

_LOGGER = logging.getLogger(__name__)

type WarpCoreConfigEntry = ConfigEntry[WarpCoreCoordinator]


class WarpCoreCoordinator(DataUpdateCoordinator[WarpCoreState]):
    """Asks the core for its state now and then, and sends the entities' commands."""

    def __init__(self, hass: HomeAssistant, entry: WarpCoreConfigEntry, device: WarpCoreDevice) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=device.name, update_interval=UPDATE_INTERVAL)
        self.device = device

    async def _async_update_data(self) -> WarpCoreState:
        try:
            return await self.device.query()
        except WarpCoreError as err:
            raise UpdateFailed(str(err)) from err

    async def async_send(self, command: str) -> None:
        """Send a command and take the state the core reports after it."""
        try:
            state = await self.device.send(command)
        except WarpCoreError as err:
            raise HomeAssistantError(str(err)) from err
        self.async_set_updated_data(state)
