"""The warp factor: the speed of the pulses."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import WarpCoreConfigEntry, WarpCoreCoordinator
from .entity import WarpCoreEntity
from .protocol import warp_command


async def async_setup_entry(
    hass: HomeAssistant, entry: WarpCoreConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the warp factor."""
    async_add_entities([WarpFactor(entry.runtime_data)])


class WarpFactor(WarpCoreEntity, NumberEntity):
    """Warp factor 1-9."""

    _attr_translation_key = "warp_factor"
    _attr_native_min_value = 1
    _attr_native_max_value = 9
    _attr_native_step = 1
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: WarpCoreCoordinator) -> None:
        super().__init__(coordinator, "warp_factor")

    @property
    def native_value(self) -> int:
        return self.coordinator.data.warp

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.async_send(warp_command(int(value)))
