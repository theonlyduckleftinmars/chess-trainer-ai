import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FAKE = Path(__file__).with_name("fake_engine.py")
LOGS = ("pids", "env", "commands")


@dataclass(frozen=True)
class Installed:
    directory: Path
    path: Path

    def lines(self, name: str) -> list[str]:
        log = self.directory / f"{name}.log"
        return log.read_text().splitlines() if log.exists() else []

    def pids(self) -> list[int]:
        return [int(line) for line in self.lines("pids")]


def install_fake(directory: Path, **changes: Any) -> Installed:
    """Writes a program that answers like Stockfish. `changes` say how it behaves: its
    `name`, the `score` it gives, `go_seconds` it takes, `die_on_search` (the number of
    the search it dies in), `options` (whether it has Threads and Hash), and a `gate`
    file that holds every search for as long as it exists.
    """
    config_path = directory / "config.json"
    config = {
        "name": "Stockfish 19",
        "score": "cp 30",
        "options": True,
        "go_seconds": 0,
        "die_on_search": 0,
        "gate": "",
        **{name: str(directory / f"{name}.log") for name in LOGS},
        **changes,
    }
    config_path.write_text(json.dumps(config))
    wrapper = directory / "stockfish"
    wrapper.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{FAKE}" "{config_path}"\n')
    wrapper.chmod(0o700)
    return Installed(directory, wrapper)
