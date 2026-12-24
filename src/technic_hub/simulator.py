from __future__ import annotations

from collections.abc import Callable

from .mk6_protocol import MK6_PORTS


class SimulatorHub:
    motor_ports = MK6_PORTS

    def __init__(self) -> None:
        self.motor_callback: Callable[[str, int], None] | None = None
        self.sensor_callback: Callable[[int, int], None] | None = None
        self.sensors = {port: 0 for port in ("A", "B", "C", "D")}

    async def set_motor(self, port: str, power: int) -> None:
        if self.motor_callback:
            self.motor_callback(port, max(-100, min(100, power)))

    async def stop_motor(self, port: str) -> None:
        if self.motor_callback:
            self.motor_callback(port, 0)

    async def watch_sensor(self, port: str, mode: int = 0) -> None:
        self.set_sensor(port, self.sensors.get(port, 0))

    def set_sensor(self, port: str, value: int) -> None:
        self.sensors[port] = value
        if self.sensor_callback:
            self.sensor_callback(ord(port) - ord("A"), value)

