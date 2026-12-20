"""Base entity for the warp core."""

from __future__ import annotations

from homeassistant.const import CONF_ADDRESS
from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import WarpCoreCoordinator


class WarpCoreEntity(CoordinatorEntity[WarpCoreCoordinator]):
    """An entity of the warp core device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: WarpCoreCoordinator, key: str) -> None:
        super().__init__(coordinator)
        address: str = coordinator.config_entry.data[CONF_ADDRESS]
        self._attr_unique_id = f"{address}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, address)},
            connections={(CONNECTION_BLUETOOTH, address)},
            name=coordinator.config_entry.title,
            manufacturer="DIY",
            model="Warp core replica (Arduino + HM-10)",
        )
