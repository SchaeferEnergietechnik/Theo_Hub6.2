from technic_hub.models import Block, Program
from technic_hub.storage import ProgramStore


def test_program_store_round_trip(tmp_path) -> None:
    path = tmp_path / "programs.json"
    store = ProgramStore(path)
    programs = [
        Program(
            "Bagger fahren",
            [
                Block("motor", {"port": "A", "power": 80, "duration_ms": 500}),
                Block("wait", {"duration_ms": 250}),
            ],
        )
    ]

    store.save(programs)

    assert store.load() == programs


def test_missing_program_store_is_empty(tmp_path) -> None:
    assert ProgramStore(tmp_path / "missing.json").load() == []

