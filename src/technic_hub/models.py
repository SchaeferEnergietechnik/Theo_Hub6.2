from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


PORTS = ("A", "B", "C", "D")
BLOCK_TYPES = (
    "motor",
    "stop",
    "wait",
    "wait_sensor",
    "repeat_previous",
)


@dataclass
class Block:
    kind: str
    parameters: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.kind not in BLOCK_TYPES:
            raise ValueError(f"Unbekannter Blocktyp: {self.kind}")

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind, "parameters": self.parameters}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Block":
        if not isinstance(value, dict):
            raise ValueError("Ein Block muss ein JSON-Objekt sein.")
        parameters = value.get("parameters", {})
        if not isinstance(parameters, dict):
            raise ValueError("Blockparameter müssen ein Objekt sein.")
        return cls(str(value.get("kind", "")), parameters)

    def description(self) -> str:
        p = self.parameters
        if self.kind == "motor":
            duration = int(p.get("duration_ms", 0))
            suffix = "dauerhaft" if duration == 0 else f"für {duration / 1000:g} s"
            return f"Motor {p.get('port', 'A')}: {int(p.get('power', 0)):+d}% {suffix}"
        if self.kind == "stop":
            return f"Motor {p.get('port', 'A')} stoppen"
        if self.kind == "wait":
            return f"{int(p.get('duration_ms', 1000)) / 1000:g} s warten"
        if self.kind == "wait_sensor":
            return (
                f"Warten: Sensor {p.get('port', 'A')} {p.get('comparison', '>=')} "
                f"{p.get('threshold', 0)} (max. {int(p.get('timeout_ms', 5000)) / 1000:g} s)"
            )
        if self.kind == "repeat_previous":
            return f"Vorherige {int(p.get('steps', 1))} Schritte {int(p.get('count', 2))}× wiederholen"
        return self.kind


@dataclass
class Program:
    name: str
    blocks: list[Block] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "blocks": [block.to_dict() for block in self.blocks],
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> "Program":
        if not isinstance(value, dict):
            raise ValueError("Ein Programm muss ein JSON-Objekt sein.")
        blocks = value.get("blocks", [])
        if not isinstance(blocks, list):
            raise ValueError("Programmschritte müssen eine Liste sein.")
        name = value.get("name", "Unbenannt")
        return cls(str(name), [Block.from_dict(block) for block in blocks])

