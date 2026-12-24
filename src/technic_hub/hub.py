from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from threading import Thread
from typing import Any

from bleak import BleakClient, BleakScanner
from bleak.backends.device import BLEDevice

from .models import PORTS
from .protocol import (
    HUB_NAME_PREFIXES,
    LWP_CHARACTERISTIC_UUID,
    LWP_SERVICE_UUID,
    all_ports_off,
    decode_sensor_value,
    enable_sensor,
    motor_power,
    motor_stop,
)


ConnectionCallback = Callable[[str], None]
SensorCallback = Callable[[int, int], None]
ErrorCallback = Callable[[str], None]


class HubConnection:
    motor_ports = PORTS

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = Thread(target=self._loop.run_forever, daemon=True)
        self._client: BleakClient | None = None
        self._device: BLEDevice | None = None
        self.sensor_callback: SensorCallback | None = None
        self.error_callback: ErrorCallback | None = None
        self.disconnected_callback: ConnectionCallback | None = None

    def start(self) -> None:
        if not self._thread.is_alive():
            self._thread.start()

    def submit(self, coroutine: Coroutine[Any, Any, Any]) -> asyncio.Future[Any]:
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop)

    @property
    def is_connected(self) -> bool:
        return bool(self._client and self._client.is_connected)

    async def discover(self) -> list[tuple[str, str]]:
        advertised = await BleakScanner.discover(timeout=7.0, return_adv=True)
        name_prefixes = tuple(prefix.casefold() for prefix in HUB_NAME_PREFIXES)
        valid = []
        for device, advertisement in advertised.values():
            has_lwp_service = LWP_SERVICE_UUID.casefold() in {
                service_uuid.casefold() for service_uuid in advertisement.service_uuids
            }
            has_known_name = bool(
                device.name and device.name.casefold().startswith(name_prefixes)
            )
            if has_lwp_service or has_known_name:
                valid.append((device.name or "Technic Hub", device.address))
        return valid

    async def connect(self, address: str) -> str:
        if self.is_connected:
            await self.disconnect()
        self._device = await BleakScanner.find_device_by_address(address, timeout=10.0)
        if self._device is None:
            self._device = await BleakScanner.find_device_by_address(address, timeout=3.0)
        if self._device is None:
            raise RuntimeError("Der Technic Hub wurde nicht gefunden. Schalte ihn erneut ein.")
        self._client = BleakClient(
            self._device,
            disconnected_callback=lambda _client: self._handle_disconnected(),
        )
        try:
            await self._client.connect(timeout=15.0)
            await self._client.start_notify(
                LWP_CHARACTERISTIC_UUID,
                self._notification,
            )
        except Exception:
            self._client = None
            raise
        return self._device.name or "Technic Hub"

    async def disconnect(self) -> None:
        if self._client:
            client = self._client
            self._client = None
            try:
                for command in all_ports_off():
                    await client.write_gatt_char(LWP_CHARACTERISTIC_UUID, command)
                await asyncio.sleep(0.1)
            finally:
                await client.disconnect()

    async def set_motor(self, port: str, power: int) -> None:
        await self._write(motor_power(port, power))

    async def stop_motor(self, port: str) -> None:
        await self._write(motor_stop(port))

    async def watch_sensor(self, port: str, mode: int = 0) -> None:
        await self._write(enable_sensor(port, mode))

    async def _write(self, payload: bytes) -> None:
        if not self.is_connected or self._client is None:
            raise RuntimeError("Kein Technic Hub verbunden.")
        await self._client.write_gatt_char(
            LWP_CHARACTERISTIC_UUID,
            payload,
            response=False,
        )

    def _notification(self, _characteristic: Any, data: bytearray) -> None:
        decoded = decode_sensor_value(bytes(data))
        if decoded and self.sensor_callback:
            self.sensor_callback(*decoded)

    def _handle_disconnected(self) -> None:
        self._client = None
        if self.disconnected_callback:
            self.disconnected_callback("Die Verbindung zum Technic Hub wurde getrennt.")

