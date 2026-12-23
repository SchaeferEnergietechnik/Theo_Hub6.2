import asyncio

import pytest

from technic_hub.hub import BleakScanner, HubConnection
from technic_hub.protocol import decode_sensor_value, enable_sensor, motor_power, packet


def test_packet_includes_lwp_length_and_hub_id() -> None:
    assert packet(0x02, b"\x03") == b"\x04\x00\x02\x03"


def test_motor_power_generates_write_direct_message() -> None:
    assert motor_power("B", 75) == b"\x08\x00\x81\x01\x11\x51\x00\x4b"


def test_motor_power_clamps_and_encodes_reverse_direction() -> None:
    assert motor_power("A", -200)[-1] == 0x9C
    assert motor_power("D", 200)[-1] == 100


def test_sensor_setup_has_port_mode_delta_and_notifications() -> None:
    assert enable_sensor("C", mode=2, delta=16) == (
        b"\x0a\x00\x41\x02\x02\x10\x00\x00\x00\x01"
    )


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (b"\x05\x00\x45\x00\x07", (0, 7)),
        (b"\x08\x00\x45\x01\x00\x80\x00\x00", (1, 32768)),
        (b"\x04\x00\x01\x00", None),
        (b"", None),
    ],
)
def test_decode_sensor_value(message: bytes, expected: tuple[int, int] | None) -> None:
    assert decode_sensor_value(message) == expected


def test_invalid_port_is_rejected() -> None:
    with pytest.raises(ValueError, match="A, B, C oder D"):
        motor_power("E", 10)


def test_discovery_does_not_require_advertised_service(monkeypatch: pytest.MonkeyPatch) -> None:
    async def discover(*, timeout: float, **kwargs: object) -> list[object]:
        assert timeout == 7.0
        assert kwargs == {"return_adv": True}
        device = type("Device", (), {"name": "TECHNIC HUB 1", "address": "AA"})()
        unrelated = type("Device", (), {"name": "Unrelated", "address": "BB"})()
        no_services = type("Advertisement", (), {"service_uuids": []})()
        return {"AA": (device, no_services), "BB": (unrelated, no_services)}

    monkeypatch.setattr(BleakScanner, "discover", discover)

    assert asyncio.run(HubConnection().discover()) == [("TECHNIC HUB 1", "AA")]


def test_discovery_finds_renamed_hub_by_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def discover(*, timeout: float, **kwargs: object) -> dict[str, object]:
        device = type("Device", (), {"name": "Motor Theo", "address": "AA"})()
        advertisement = type(
            "Advertisement",
            (),
            {"service_uuids": ["00001623-1212-efde-1623-785feabcd123"]},
        )()
        return {"AA": (device, advertisement)}

    monkeypatch.setattr(BleakScanner, "discover", discover)

    assert asyncio.run(HubConnection().discover()) == [("Motor Theo", "AA")]

