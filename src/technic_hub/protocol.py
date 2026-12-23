from __future__ import annotations

import struct


HUB_NAME_PREFIXES = ("Technic Hub", "LEGO Technic Hub")
LWP_SERVICE_UUID = "00001623-1212-efde-1623-785feabcd123"
LWP_CHARACTERISTIC_UUID = "00001624-1212-efde-1623-785feabcd123"
PORT_IDS = {"A": 0, "B": 1, "C": 2, "D": 3}


def packet(message_type: int, payload: bytes = b"") -> bytes:
    message = bytes((message_type,)) + payload
    length = len(message) + 2
    if length > 127:
        raise ValueError("LEGO Wireless Protocol-Nachricht ist zu lang.")
    return bytes((length, 0x00)) + message


def require_port(port: str) -> int:
    try:
        return PORT_IDS[port.upper()]
    except KeyError as exc:
        raise ValueError("Der Port muss A, B, C oder D sein.") from exc


def motor_power(port: str, power: int) -> bytes:
    power = max(-100, min(100, int(power)))
    # Port Output Command: startup/completion 0x11, write-direct 0x51, mode 0.
    return packet(0x81, bytes((require_port(port), 0x11, 0x51, 0x00, power & 0xFF)))


def motor_stop(port: str) -> bytes:
    return motor_power(port, 0)


def enable_sensor(port: str, mode: int = 0, delta: int = 1) -> bytes:
    if not 0 <= mode <= 255:
        raise ValueError("Sensormodus muss zwischen 0 und 255 liegen.")
    if not 0 <= delta <= 0xFFFFFFFF:
        raise ValueError("Sensorintervall ist ungültig.")
    return packet(
        0x41,
        bytes((require_port(port), mode)) + struct.pack("<I", delta) + b"\x01",
    )


def decode_sensor_value(data: bytes) -> tuple[int, int] | None:
    if len(data) < 5 or data[2] != 0x45:
        return None
    port = data[3]
    raw = data[4:]
    if len(raw) >= 4:
        value = int.from_bytes(raw[:4], "little", signed=True)
    elif len(raw) >= 2:
        value = int.from_bytes(raw[:2], "little", signed=True)
    elif raw:
        value = int.from_bytes(raw[:1], "little", signed=True)
    else:
        return port, 0
    return port, value


def all_ports_off() -> tuple[bytes, ...]:
    return tuple(motor_stop(port) for port in PORT_IDS)

