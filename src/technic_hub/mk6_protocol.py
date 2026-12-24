from __future__ import annotations

from collections.abc import Sequence


MK6_PORTS = ("A", "B", "C", "D", "E", "F")
MANUFACTURER_ID = 0xFFF0
_PREAMBLE = (0x71, 0x0F, 0x55)
_ADDRESS = (0xC1, 0xC2, 0xC3, 0xC4, 0xC5)


def _reverse_bits(value: int, width: int = 8) -> int:
    result = 0
    for _ in range(width):
        result = (result << 1) | (value & 1)
        value >>= 1
    return result


def _crc16(data: Sequence[int]) -> int:
    crc = 0xFFFF
    for value in (*reversed(_ADDRESS), *(_reverse_bits(item) for item in data)):
        crc ^= value << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return _reverse_bits(crc, 16) ^ 0xFFFF


def _whiten(buffer: list[int], start: int, length: int, seed: int) -> None:
    state = [1, *((seed >> shift) & 1 for shift in range(5, -1, -1))]
    for index in range(start, start + length):
        output = 0
        for bit in range(8):
            state_3, state_6 = state[3], state[6]
            state[3], state[2], state[1], state[0] = (
                state[2],
                state[1],
                state[0],
                state[6],
            )
            state[6], state[5] = state[5], state[4]
            state[4] = state_3 ^ state_6
            output |= (state[0] ^ ((buffer[index] >> bit) & 1)) << bit
        buffer[index] = output


def encode_advertisement(telegram: bytes) -> bytes:
    if not telegram:
        raise ValueError("Das Mould-King-Telegramm darf nicht leer sein.")

    header_offset = 15
    frame = [0] * header_offset
    frame.extend(_reverse_bits(value) for value in (*_PREAMBLE, *_ADDRESS[::-1]))
    frame.extend(telegram)
    crc = _crc16(telegram)
    frame.extend((crc & 0xFF, crc >> 8))

    frame_start = header_offset + len(_PREAMBLE)
    _whiten(frame, frame_start, len(_ADDRESS) + len(telegram) + 2, 0x3F)
    _whiten(frame, 0, len(frame), 0x25)
    return bytes(frame[header_offset:])


def windows_manufacturer_data(telegram: bytes) -> bytes:
    # Windows sendet keine Flags; drei Füllbytes halten die Whitening-Folge ausgerichtet.
    data = bytearray(3)
    data.extend(encode_advertisement(telegram))
    data.extend(index + 1 for index in range(len(data), 27))
    return bytes(data)


def connect_telegram(app_id: tuple[int, int]) -> bytes:
    _validate_app_id(app_id)
    return bytes((0x6D, *app_id, 0x80, 0x80, 0x80, 0x80, 0x92))


def command_telegram(
    app_id: tuple[int, int],
    device: int,
    powers: Sequence[int],
) -> bytes:
    _validate_app_id(app_id)
    if device not in (1, 2, 3):
        raise ValueError("Das MK6.0-Modul unterstützt Geräteplätze 1, 2 und 3.")
    if len(powers) != len(MK6_PORTS):
        raise ValueError("Für das MK6.0-Modul werden sechs Motorwerte benötigt.")

    start = 0x60 + device
    values = bytes(_channel_value(power) for power in powers)
    return bytes((start, *app_id)) + values + bytes((0xFF - start,))


def _channel_value(power: int) -> int:
    power = max(-100, min(100, int(power)))
    if power > 0:
        return min(0xFF, int(0x80 + (power / 100) * 0x80))
    if power < 0:
        return int(0x80 - (-power / 100) * 0x80)
    return 0x80


def _validate_app_id(app_id: tuple[int, int]) -> None:
    if len(app_id) != 2 or any(not 0 <= value <= 0xFF for value in app_id):
        raise ValueError("Die MK6.0-App-ID muss aus zwei Bytes bestehen.")
