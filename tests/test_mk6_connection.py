import asyncio
import enum
import sys
import types

from technic_hub import mk6
from technic_hub.mk6_protocol import (
    MANUFACTURER_ID,
    command_telegram,
    connect_telegram,
    encode_advertisement,
)


def _install_winrt_mocks(monkeypatch, publishers, flags_supported=True):
    packages = (
        "winrt",
        "winrt.windows",
        "winrt.windows.devices",
        "winrt.windows.devices.bluetooth",
        "winrt.windows.devices.bluetooth.advertisement",
        "winrt.windows.storage",
        "winrt.windows.storage.streams",
    )
    modules = {}
    for package in packages:
        module = types.ModuleType(package)
        module.__path__ = []
        modules[package] = module
        monkeypatch.setitem(sys.modules, package, module)
        parent, _, name = package.rpartition(".")
        if parent:
            setattr(modules[parent], name, module)

    class PublisherStatus(enum.Enum):
        STARTED = "started"
        ABORTED = "aborted"

    class AdvertisementFlags(enum.IntFlag):
        GENERAL_DISCOVERABLE_MODE = 0x02
        CLASSIC_NOT_SUPPORTED = 0x04

    class ManufacturerData:
        company_id = 0
        data = b""

    class Advertisement:
        def __init__(self):
            self.manufacturer_data = []
            self.data_sections = []
            self._flags = 0

        @property
        def flags(self):
            return self._flags

        @flags.setter
        def flags(self, value):
            if not flags_supported:
                raise TypeError("cannot be made from a Python value yet")
            self._flags = value

    class DataSection:
        data_type = 0
        data = b""

    class Publisher:
        def __init__(self):
            self.status = PublisherStatus.STARTED
            self.advertisement = Advertisement()
            publishers.append(self)

        def start(self):
            pass

        def stop(self):
            pass

    class Writer:
        def write_bytes(self, value):
            self.value = bytes(value)

        def write_byte(self, value):
            self.value = bytes((value,))

        def detach_buffer(self):
            return self.value

    advertisement_module = modules["winrt.windows.devices.bluetooth.advertisement"]
    advertisement_module.BluetoothLEAdvertisementDataSection = DataSection
    advertisement_module.BluetoothLEAdvertisementFlags = AdvertisementFlags
    advertisement_module.BluetoothLEAdvertisementPublisher = Publisher
    advertisement_module.BluetoothLEAdvertisementPublisherStatus = PublisherStatus
    advertisement_module.BluetoothLEManufacturerData = ManufacturerData
    modules["winrt.windows.storage.streams"].DataWriter = Writer


def test_mk6_app_id_is_reused_between_connection_instances(monkeypatch):
    class Settings:
        class Status:
            NoError = 0

        values = {}

        def __init__(self, _organization, _application):
            pass

        def contains(self, key):
            return key in self.values

        def value(self, key):
            return self.values[key]

        def setValue(self, key, value):
            self.values[key] = value

        def sync(self):
            pass

        def status(self):
            return self.Status.NoError

    monkeypatch.setattr(mk6, "QSettings", Settings)

    first = mk6._load_or_create_app_id()
    second = mk6._load_or_create_app_id()

    assert first == second


def test_mk6_connection_broadcasts_connect_command_and_neutral_stop(monkeypatch):
    publishers = []
    _install_winrt_mocks(monkeypatch, publishers)
    monkeypatch.setattr(mk6, "sys", types.SimpleNamespace(platform="win32"))
    monkeypatch.setattr(mk6, "_load_or_create_app_id", lambda: (0x7B, 0xA7))

    async def no_wait(_delay):
        return None

    monkeypatch.setattr(mk6.asyncio, "sleep", no_wait)
    async def exercise_connection():
        connection = mk6.MouldKingMK6Connection()
        name = await connection.connect(2)
        await connection.set_motor("F", -50)
        await connection.disconnect()
        return connection, name

    connection, name = asyncio.run(exercise_connection())
    assert name == "Mould King MK6.0 (Geräteplatz 2)"
    assert publishers[0].advertisement.flags == 0x06
    first_data = publishers[0].advertisement.manufacturer_data[0]
    assert first_data.company_id == MANUFACTURER_ID
    assert first_data.data == encode_advertisement(connect_telegram(connection._app_id))

    command_data = publishers[2].advertisement.manufacturer_data[0]
    assert command_data.data == encode_advertisement(
        command_telegram(connection._app_id, 2, [0, 0, 0, 0, 0, -50])
    )

    neutral_data = publishers[-1].advertisement.manufacturer_data[0]
    assert neutral_data.data == encode_advertisement(
        command_telegram(connection._app_id, 2, [0] * 6)
    )
    assert not connection.is_connected


def test_mk6_connection_falls_back_to_flags_data_section(monkeypatch):
    publishers = []
    _install_winrt_mocks(monkeypatch, publishers, flags_supported=False)
    monkeypatch.setattr(mk6, "sys", types.SimpleNamespace(platform="win32"))
    monkeypatch.setattr(mk6, "_load_or_create_app_id", lambda: (0x7B, 0xA7))

    async def no_wait(_delay):
        return None

    monkeypatch.setattr(mk6.asyncio, "sleep", no_wait)

    asyncio.run(mk6.MouldKingMK6Connection().connect(1))

    section = publishers[0].advertisement.data_sections[0]
    assert section.data_type == 0x01
    assert section.data == b"\x06"
