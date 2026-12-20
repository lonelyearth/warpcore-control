"""Setting up the warp core and using its entities, against the fake core."""

from datetime import timedelta

import pytest

from homeassistant.components.light import ATTR_BRIGHTNESS, ATTR_EFFECT, ATTR_EFFECT_LIST, ATTR_HS_COLOR
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.warpcore.const import DISCONNECT_DELAY, UPDATE_INTERVAL

LIGHT = "light.warpcore"
WARP = "number.warpcore_warp_factor"


async def tick(hass, delta: timedelta) -> None:
    """Let time pass. Scheduled refreshes run as background tasks, so wait for those too."""
    async_fire_time_changed(hass, dt_util.utcnow() + delta)
    await hass.async_block_till_done(wait_background_tasks=True)


async def setup(hass, entry):
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_reads_state(hass: HomeAssistant, core, entry):
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED
    assert core.commands == ["<Q>"]

    light = hass.states.get(LIGHT)
    assert light.state == STATE_ON
    assert light.attributes[ATTR_BRIGHTNESS] == 160
    assert light.attributes[ATTR_HS_COLOR] == pytest.approx((225.882, 100.0), abs=0.01)
    assert light.attributes[ATTR_EFFECT] == "Standard"
    assert light.attributes[ATTR_EFFECT_LIST] == [
        "Standard", "Breach", "Rainbow", "Fade", "Slow Fade", "Red Alert", "Engage", "Idle"
    ]
    assert hass.states.get(WARP).state == "2"


async def test_light_commands(hass: HomeAssistant, core, entry):
    await setup(hass, entry)

    await hass.services.async_call(
        "light", "turn_on",
        {ATTR_ENTITY_ID: LIGHT, ATTR_HS_COLOR: (120, 100), ATTR_BRIGHTNESS: 200, ATTR_EFFECT: "Red Alert"},
        blocking=True,
    )
    assert core.commands[-1] == "<,85,255,200,6,1>"
    light = hass.states.get(LIGHT)
    assert light.attributes[ATTR_EFFECT] == "Red Alert"
    assert light.attributes[ATTR_BRIGHTNESS] == 200

    await hass.services.async_call("light", "turn_off", {ATTR_ENTITY_ID: LIGHT}, blocking=True)
    assert core.commands[-1] == "<P0>"
    assert hass.states.get(LIGHT).state == STATE_OFF

    await hass.services.async_call("light", "turn_on", {ATTR_ENTITY_ID: LIGHT}, blocking=True)
    assert core.commands[-1] == "<,,,,,1>"
    assert hass.states.get(LIGHT).state == STATE_ON

    # Engage runs once and the core then reports Standard
    await hass.services.async_call("light", "turn_on", {ATTR_ENTITY_ID: LIGHT, ATTR_EFFECT: "Engage"}, blocking=True)
    assert core.commands[-1] == "<,,,,7,1>"
    assert hass.states.get(LIGHT).attributes[ATTR_EFFECT] == "Standard"


async def test_warp_factor(hass: HomeAssistant, core, entry):
    await setup(hass, entry)
    await hass.services.async_call("number", "set_value", {ATTR_ENTITY_ID: WARP, "value": 7}, blocking=True)
    assert core.commands[-1] == "<W7>"
    assert hass.states.get(WARP).state == "7"


async def test_lost_reply_is_sent_again(hass: HomeAssistant, core, entry):
    await setup(hass, entry)
    core.ignore_next = 1
    await hass.services.async_call("number", "set_value", {ATTR_ENTITY_ID: WARP, "value": 5}, blocking=True)
    assert core.commands[-2:] == ["<W5>", "<W5>"]
    assert hass.states.get(WARP).state == "5"


async def test_no_answer_raises(hass: HomeAssistant, core, entry):
    await setup(hass, entry)
    core.ignore_next = 2
    with pytest.raises(HomeAssistantError, match="did not answer"):
        await hass.services.async_call("number", "set_value", {ATTR_ENTITY_ID: WARP, "value": 5}, blocking=True)
    assert hass.states.get(WARP).state == "2"


async def test_lets_go_of_connection(hass: HomeAssistant, core, entry):
    """The HM-10 takes one connection: Home Assistant must free it for the phone."""
    await setup(hass, entry)
    client = core.clients[-1]
    assert client.is_connected
    # several commands share one connection
    await hass.services.async_call("number", "set_value", {ATTR_ENTITY_ID: WARP, "value": 3}, blocking=True)
    assert len(core.clients) == 1
    await tick(hass, timedelta(seconds=DISCONNECT_DELAY + 1))
    assert not client.is_connected
    # the next command connects again
    await hass.services.async_call("number", "set_value", {ATTR_ENTITY_ID: WARP, "value": 4}, blocking=True)
    assert len(core.clients) == 2 and core.clients[-1].is_connected


async def test_phone_connected_makes_unavailable(hass: HomeAssistant, core, entry):
    await setup(hass, entry)
    await tick(hass, timedelta(seconds=DISCONNECT_DELAY + 1))
    core.in_range = False  # a phone holds the connection, so the HM-10 is not advertising
    await tick(hass, UPDATE_INTERVAL + timedelta(seconds=DISCONNECT_DELAY + 2))
    assert hass.states.get(LIGHT).state == STATE_UNAVAILABLE
    core.in_range = True
    core.state["warp"] = 6  # changed from the phone
    await tick(hass, 2 * UPDATE_INTERVAL + timedelta(seconds=DISCONNECT_DELAY + 3))
    assert hass.states.get(LIGHT).state == STATE_ON
    assert hass.states.get(WARP).state == "6"


async def test_not_in_range_at_start_retries(hass: HomeAssistant, core, entry):
    core.in_range = False
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload_disconnects(hass: HomeAssistant, core, entry):
    await setup(hass, entry)
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert not core.clients[-1].is_connected
