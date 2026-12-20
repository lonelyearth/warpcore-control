"""Fixtures: a fake warp core in place of the Bluetooth hardware."""

from __future__ import annotations

from unittest.mock import patch

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData
import pytest

from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.const import CONF_ADDRESS
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.warpcore.const import DOMAIN, SERVICE_UUID

from .fake_core import FakeClient, FakeCore

ADDRESS = "AA:BB:CC:DD:EE:FF"
NAME = "Warpcore"
BLE_DEVICE = BLEDevice(ADDRESS, NAME, None)


def service_info(name: str = NAME, address: str = ADDRESS, uuids: list[str] | None = None) -> BluetoothServiceInfoBleak:
    uuids = [SERVICE_UUID] if uuids is None else uuids
    return BluetoothServiceInfoBleak(
        name=name,
        address=address,
        rssi=-60,
        manufacturer_data={},
        service_data={},
        service_uuids=uuids,
        source="local",
        device=BLEDevice(address, name, None),
        advertisement=AdvertisementData(
            local_name=name, manufacturer_data={}, service_data={}, service_uuids=uuids,
            tx_power=None, rssi=-60, platform_data=(),
        ),
        connectable=True,
        time=0,
        tx_power=None,
    )


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Load custom_components/warpcore in every test."""
    yield


@pytest.fixture(autouse=True)
def no_bluetooth_stack():
    """The Bluetooth integrations need adapters; the tests have none."""
    with patch("homeassistant.components.bluetooth_adapters.async_setup", return_value=True), patch(
        "homeassistant.components.bluetooth.async_setup", return_value=True
    ):
        yield


@pytest.fixture
def core():
    """The fake warp core, reachable over a fake Bluetooth connection."""
    core = FakeCore()
    core.clients = []
    core.in_range = True

    async def connect(client_class, device, name, disconnected_callback=None, **kwargs):
        client = FakeClient(core, disconnected_callback)
        core.clients.append(client)
        return client

    with patch("custom_components.warpcore.device.establish_connection", side_effect=connect), patch(
        "homeassistant.components.bluetooth.async_ble_device_from_address",
        side_effect=lambda hass, address, connectable=True: BLE_DEVICE if core.in_range else None,
    ):
        yield core


@pytest.fixture
def entry(hass):
    entry = MockConfigEntry(domain=DOMAIN, title=NAME, unique_id=ADDRESS, data={CONF_ADDRESS: ADDRESS})
    entry.add_to_hass(hass)
    return entry
