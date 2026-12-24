import asyncio

import pytest

from technic_hub.models import Block, Program
from technic_hub.mk6_protocol import MK6_PORTS
from technic_hub.runner import ProgramRunner


class FakeHub:
    def __init__(self) -> None:
        self.operations: list[tuple[str, str, int]] = []

    async def set_motor(self, port: str, power: int) -> None:
        self.operations.append(("motor", port, power))

    async def stop_motor(self, port: str) -> None:
        self.operations.append(("stop", port, 0))

    async def watch_sensor(self, port: str, mode: int = 0) -> None:
        self.operations.append(("watch", port, mode))


def test_runner_executes_and_stops_motor() -> None:
    hub = FakeHub()
    program = Program(
        "Test",
        [Block("motor", {"port": "A", "power": 40, "duration_ms": 0})],
    )

    asyncio.run(ProgramRunner(hub, lambda _port: None).run(program))

    assert hub.operations[0] == ("motor", "A", 40)
    assert hub.operations[1:] == [
        ("stop", port, 0) for port in ("A", "B", "C", "D")
    ]


def test_runner_stops_all_six_mk6_motor_ports() -> None:
    hub = FakeHub()
    hub.motor_ports = MK6_PORTS

    asyncio.run(ProgramRunner(hub, lambda _port: None).stop_all())

    assert hub.operations == [("stop", port, 0) for port in MK6_PORTS]


def test_runner_repeats_previous_steps() -> None:
    hub = FakeHub()
    program = Program(
        "Test",
        [
            Block("motor", {"port": "A", "power": 20, "duration_ms": 0}),
            Block("stop", {"port": "A"}),
            Block("repeat_previous", {"steps": 2, "count": 3}),
        ],
    )

    asyncio.run(ProgramRunner(hub, lambda _port: None).run(program))

    assert hub.operations[:6] == [
        ("motor", "A", 20),
        ("stop", "A", 0),
        ("motor", "A", 20),
        ("stop", "A", 0),
        ("motor", "A", 20),
        ("stop", "A", 0),
    ]


def test_wait_sensor_times_out_with_clear_message() -> None:
    hub = FakeHub()
    program = Program(
        "Test",
        [
            Block(
                "wait_sensor",
                {
                    "port": "B",
                    "comparison": ">=",
                    "threshold": 10,
                    "timeout_ms": 10,
                },
            )
        ],
    )

    with pytest.raises(TimeoutError, match="Sensor B"):
        asyncio.run(ProgramRunner(hub, lambda _port: 0).run(program))

