import pytest

from technic_hub.mk6_protocol import (
    command_telegram,
    connect_telegram,
    encode_advertisement,
    windows_manufacturer_data,
)


APP_ID = (0x7B, 0xA7)


def test_mk6_connect_telegram_and_advertisement_match_reference_vector() -> None:
    telegram = connect_telegram(APP_ID)

    assert telegram == bytes.fromhex("6D 7B A7 80 80 80 80 92")
    assert encode_advertisement(telegram) == bytes.fromhex(
        "6D B6 43 CF 7E 8F 47 11 88 66 59 38 D1 7A AA 26 49 5E"
    )


@pytest.mark.parametrize(
    ("device", "telegram", "encoded"),
    [
        (
            1,
            "61 7B A7 80 80 80 80 80 80 9E",
            "6D B6 43 CF 7E 8F 47 11 84 66 59 38 D1 7A AA 34 67 4A 55 BF",
        ),
        (
            2,
            "62 7B A7 80 80 80 80 80 80 9D",
            "6D B6 43 CF 7E 8F 47 11 87 66 59 38 D1 7A AA 34 67 49 A7 F9",
        ),
        (
            3,
            "63 7B A7 80 80 80 80 80 80 9C",
            "6D B6 43 CF 7E 8F 47 11 86 66 59 38 D1 7A AA 34 67 48 09 C4",
        ),
    ],
)
def test_mk6_neutral_command_matches_reference_vectors(
    device: int,
    telegram: str,
    encoded: str,
) -> None:
    raw = command_telegram(APP_ID, device, [0] * 6)

    assert raw == bytes.fromhex(telegram)
    assert encode_advertisement(raw) == bytes.fromhex(encoded)


def test_mk6_command_maps_six_motor_powers_to_channel_bytes() -> None:
    assert command_telegram(APP_ID, 1, [100, -100, 0, 1, -1, 50]) == bytes.fromhex(
        "61 7B A7 FF 00 80 81 7E C0 9E"
    )


def test_mk6_rejects_invalid_device_or_channel_count() -> None:
    with pytest.raises(ValueError, match="Geräteplätze 1, 2 und 3"):
        command_telegram(APP_ID, 4, [0] * 6)
    with pytest.raises(ValueError, match="sechs Motorwerte"):
        command_telegram(APP_ID, 1, [0] * 4)


def test_windows_manufacturer_data_matches_brickcontroller2_layout():
    telegram = connect_telegram((0x7B, 0xA7))
    data = windows_manufacturer_data(telegram)

    assert len(data) == 27
    assert data[:3] == bytes(3)
    assert data[3:21] == encode_advertisement(telegram)
    assert data[21:] == bytes(range(22, 28))
