from __future__ import annotations

import asyncio
import operator
from collections.abc import Callable
from typing import Protocol

from .models import PORTS, Block, Program


class MotorHub(Protocol):
    async def set_motor(self, port: str, power: int) -> None: ...

    async def stop_motor(self, port: str) -> None: ...

    async def watch_sensor(self, port: str, mode: int = 0) -> None: ...


COMPARE = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "=": operator.eq,
}


class ProgramRunner:
    def __init__(
        self,
        hub: MotorHub,
        sensor_value: Callable[[str], int | None],
        progress: Callable[[int, str], None] | None = None,
    ) -> None:
        self.hub = hub
        self.sensor_value = sensor_value
        self.progress = progress
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    async def run(self, program: Program) -> None:
        self._cancelled = False
        blocks = program.blocks
        executed: list[Block] = []
        index = 0
        while index < len(blocks):
            self._raise_if_cancelled()
            block = blocks[index]
            if block.kind == "repeat_previous":
                steps = max(1, int(block.parameters.get("steps", 1)))
                count = max(1, int(block.parameters.get("count", 2)))
                repeated = executed[-steps:]
                if len(repeated) != steps:
                    raise ValueError("Der Wiederholungsblock umfasst nicht genug vorherige Schritte.")
                for _ in range(count - 1):
                    for child in repeated:
                        await self._execute(child)
            else:
                await self._execute(block)
                executed.append(block)
            if self.progress:
                self.progress(index, block.description())
            index += 1
        await self.stop_all()

    async def _execute(self, block: Block) -> None:
        self._raise_if_cancelled()
        p = block.parameters
        if block.kind == "motor":
            await self.hub.set_motor(str(p.get("port", "A")), int(p.get("power", 50)))
            duration = max(0, int(p.get("duration_ms", 1000)))
            if duration:
                await asyncio.sleep(duration / 1000)
                await self.hub.stop_motor(str(p.get("port", "A")))
        elif block.kind == "stop":
            await self.hub.stop_motor(str(p.get("port", "A")))
        elif block.kind == "wait":
            await asyncio.sleep(max(0, int(p.get("duration_ms", 1000))) / 1000)
        elif block.kind == "wait_sensor":
            await self._wait_for_sensor(p)
        else:
            raise ValueError(f"Block '{block.kind}' kann nicht ausgeführt werden.")

    async def _wait_for_sensor(self, parameters: dict[str, object]) -> None:
        port = str(parameters.get("port", "A"))
        await self.hub.watch_sensor(port)
        threshold = int(parameters.get("threshold", 0))
        comparison = str(parameters.get("comparison", ">="))
        timeout = max(0, int(parameters.get("timeout_ms", 5000))) / 1000
        predicate = COMPARE.get(comparison)
        if predicate is None:
            raise ValueError(f"Unbekannter Sensorvergleich: {comparison}")
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while loop.time() < deadline:
            self._raise_if_cancelled()
            value = self.sensor_value(port)
            if value is not None and predicate(value, threshold):
                return
            await asyncio.sleep(0.05)
        raise TimeoutError(
            f"Sensor {port} hat innerhalb von {timeout:g} Sekunden keine "
            f"passende Messung geliefert."
        )

    async def stop_all(self) -> None:
        for port in getattr(self.hub, "motor_ports", PORTS):
            await self.hub.stop_motor(port)

    def _raise_if_cancelled(self) -> None:
        if self._cancelled:
            raise asyncio.CancelledError

