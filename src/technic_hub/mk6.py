from __future__ import annotations

import asyncio
import secrets
import sys
from typing import Any

from PySide6.QtCore import QSettings

from .mk6_protocol import (
    MANUFACTURER_ID,
    MK6_PORTS,
    command_telegram,
    connect_telegram,
    encode_advertisement,
)


def _load_or_create_app_id() -> tuple[int, int]:
    settings = QSettings("Schaefer Energietechnik", "Technic Hub Studio")
    key = "MouldKing/AppId"
    if settings.contains(key):
        stored = settings.value(key)
        if not isinstance(stored, str) or len(stored) != 4:
            raise RuntimeError("Die gespeicherte Mould-King-App-ID ist ungültig.")
        try:
            app_id = bytes.fromhex(stored)
        except ValueError as exc:
            raise RuntimeError("Die gespeicherte Mould-King-App-ID ist ungültig.") from exc
        return app_id[0], app_id[1]

    app_id = secrets.token_bytes(2)
    settings.setValue(key, app_id.hex())
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        raise RuntimeError("Die Mould-King-App-ID konnte nicht gespeichert werden.")
    return app_id[0], app_id[1]


class MouldKingMK6Connection:
    motor_ports = MK6_PORTS

    def __init__(self) -> None:
        self._app_id = _load_or_create_app_id()
        self._device = 1
        self._powers = [0] * len(MK6_PORTS)
        self._publisher: Any | None = None
        self._publish_lock = asyncio.Lock()
        self._command_lock = asyncio.Lock()
        self._command_revision = 0
        self._published_revision = -1

    @property
    def is_connected(self) -> bool:
        return self._publisher is not None

    async def connect(self, device: int) -> str:
        if sys.platform != "win32":
            raise RuntimeError(
                "Das MK6.0-Modul kann in dieser App nur unter Windows gesteuert werden."
            )
        if device not in (1, 2, 3):
            raise ValueError("Das MK6.0-Modul unterstützt Geräteplätze 1, 2 und 3.")
        if self.is_connected:
            await self.disconnect()

        self._device = device
        self._powers = [0] * len(MK6_PORTS)
        self._command_revision += 1
        try:
            await self._publish(connect_telegram(self._app_id))
            await asyncio.sleep(0.75)
            await self._publish(self._command())
            self._published_revision = self._command_revision
        except Exception:
            await self._stop_publisher()
            raise
        return f"Mould King MK6.0 (Geräteplatz {device})"

    async def disconnect(self) -> None:
        if self._publisher is None:
            return
        self._powers = [0] * len(MK6_PORTS)
        self._command_revision += 1
        await self._publish_latest_command()
        await asyncio.sleep(0.4)
        await self._stop_publisher()

    async def set_motor(self, port: str, power: int) -> None:
        if not self.is_connected:
            raise RuntimeError("Kein Mould-King-MK6.0-Modul aktiv.")
        try:
            index = MK6_PORTS.index(port.upper())
        except ValueError as exc:
            raise ValueError("Der MK6.0-Port muss A, B, C, D, E oder F sein.") from exc
        self._powers[index] = max(-100, min(100, int(power)))
        self._command_revision += 1
        await self._publish_latest_command()

    async def stop_motor(self, port: str) -> None:
        await self.set_motor(port, 0)

    async def watch_sensor(self, port: str, mode: int = 0) -> None:
        raise RuntimeError("Das MK6.0-Modul sendet keine Sensorwerte an die App zurück.")

    def _command(self) -> bytes:
        return command_telegram(self._app_id, self._device, self._powers)

    async def _publish_latest_command(self) -> None:
        async with self._command_lock:
            if self._published_revision == self._command_revision:
                return
            revision = self._command_revision
            await self._publish(self._command())
            self._published_revision = revision

    async def _publish(self, telegram: bytes) -> None:
        try:
            from winrt.windows.devices.bluetooth.advertisement import (
                BluetoothLEAdvertisementDataSection,
                BluetoothLEAdvertisementFlags,
                BluetoothLEAdvertisementPublisher,
                BluetoothLEAdvertisementPublisherStatus,
                BluetoothLEManufacturerData,
            )
            from winrt.windows.storage.streams import DataWriter
        except ImportError as exc:
            raise RuntimeError(
                "Für MK6.0 fehlt die Windows-Bluetooth-Komponente. "
                "Bitte die App-Abhängigkeiten installieren."
            ) from exc

        async with self._publish_lock:
            await self._stop_publisher()

            writer = DataWriter()
            writer.write_bytes(encode_advertisement(telegram))
            manufacturer_data = BluetoothLEManufacturerData()
            manufacturer_data.company_id = MANUFACTURER_ID
            manufacturer_data.data = writer.detach_buffer()

            publisher = BluetoothLEAdvertisementPublisher()
            self._set_advertisement_flags(
                publisher,
                BluetoothLEAdvertisementFlags,
                BluetoothLEAdvertisementDataSection,
                DataWriter,
            )
            publisher.advertisement.manufacturer_data.append(manufacturer_data)
            publisher.start()

            for _ in range(40):
                status = publisher.status
                if status == BluetoothLEAdvertisementPublisherStatus.STARTED:
                    self._publisher = publisher
                    return
                if status == BluetoothLEAdvertisementPublisherStatus.ABORTED:
                    raise RuntimeError(
                        "Windows konnte die MK6.0-Bluetooth-Werbung nicht starten. "
                        "Prüfe Bluetooth und die Berechtigungen der App."
                    )
                await asyncio.sleep(0.05)

            publisher.stop()
            raise TimeoutError("Windows hat die MK6.0-Bluetooth-Werbung nicht gestartet.")

    @staticmethod
    def _set_advertisement_flags(
        publisher: Any,
        flags_type: Any,
        section_type: Any,
        writer_type: Any,
    ) -> None:
        # Das Modul erwartet die drei Flags-Bytes im Paket, sonst passt die
        # vorberechnete BLE-Whitening-Folge nicht mehr.
        flags = flags_type.GENERAL_DISCOVERABLE_MODE | flags_type.CLASSIC_NOT_SUPPORTED
        try:
            publisher.advertisement.flags = flags
            return
        except Exception:
            # Neuere winrt-Versionen können IReference-Werte nicht aus Python erzeugen.
            pass
        writer = writer_type()
        writer.write_byte(int(flags))
        section = section_type()
        section.data_type = 0x01
        section.data = writer.detach_buffer()
        publisher.advertisement.data_sections.append(section)

    async def _stop_publisher(self) -> None:
        publisher = self._publisher
        self._publisher = None
        if publisher is not None:
            publisher.stop()
            await asyncio.sleep(0.1)
