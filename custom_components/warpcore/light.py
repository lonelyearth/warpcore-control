"""The warp core as a light: power, brightness, colour, and the patterns as effects."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_EFFECT,
    ATTR_HS_COLOR,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import WarpCoreConfigEntry, WarpCoreCoordinator
from .entity import WarpCoreEntity
from .protocol import PATTERNS, POWER_OFF, full_command

PATTERN_BY_NAME = {name: number for number, name in PATTERNS.items()}


async def async_setup_entry(
    hass: HomeAssistant, entry: WarpCoreConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    """Add the warp core light."""
    async_add_entities([WarpCoreLight(entry.runtime_data)])


class WarpCoreLight(WarpCoreEntity, LightEntity):
    """The warp core. Off fades the core out; on spins it up again (the Engage sequence)."""

    _attr_name = None  # the device's own name
    _attr_color_mode = ColorMode.HS
    _attr_supported_color_modes = {ColorMode.HS}
    _attr_supported_features = LightEntityFeature.EFFECT
    _attr_effect_list = list(PATTERNS.values())

    def __init__(self, coordinator: WarpCoreCoordinator) -> None:
        super().__init__(coordinator, "light")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.power

    @property
    def brightness(self) -> int:
        return self.coordinator.data.brightness

    @property
    def hs_color(self) -> tuple[float, float]:
        # the core's hue and saturation run 0-255; Home Assistant's 0-360 and 0-100
        return (self.coordinator.data.hue * 360 / 255, self.coordinator.data.saturation * 100 / 255)

    @property
    def effect(self) -> str | None:
        return self.coordinator.data.pattern_name

    async def async_turn_on(self, **kwargs: Any) -> None:
        fields: dict[str, Any] = {"power": True}
        if ATTR_BRIGHTNESS in kwargs:
            fields["brightness"] = max(1, min(255, round(kwargs[ATTR_BRIGHTNESS])))
        if ATTR_HS_COLOR in kwargs:
            hue, saturation = kwargs[ATTR_HS_COLOR]
            fields["hue"] = min(255, round(hue * 255 / 360))
            fields["saturation"] = min(255, round(saturation * 255 / 100))
        if (effect := kwargs.get(ATTR_EFFECT)) in PATTERN_BY_NAME:
            fields["pattern"] = PATTERN_BY_NAME[effect]
        await self.coordinator.async_send(full_command(**fields))

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_send(POWER_OFF)
