from __future__ import annotations

import json
import os
from pathlib import Path

from .models import Program


def programs_path() -> Path:
    appdata = os.environ.get("APPDATA")
    base = Path(appdata) if appdata else Path.home() / ".local" / "share"
    return base / "TechnicHubStudio" / "programs.json"


class ProgramStore:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path or programs_path()

    def load(self) -> list[Program]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(raw, list):
                raise ValueError("Die Programmbibliothek ist keine Liste.")
            return [Program.from_dict(item) for item in raw]
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError(f"Programme konnten nicht geladen werden: {exc}") from exc

    def save(self, programs: list[Program]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps(
                [program.to_dict() for program in programs],
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        temporary.replace(self.path)

