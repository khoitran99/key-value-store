import json
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass
class LogEntry:
    key: str
    value: str | None
    timestamp: float
    vector_clock: dict[str, int]


class CommitLog:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, entry: LogEntry) -> None:
        with self._path.open("a") as f:
            f.write(json.dumps(asdict(entry)) + "\n")

    def read_all(self) -> list[LogEntry]:
        if not self._path.exists():
            return []
        entries: list[LogEntry] = []
        with self._path.open() as f:
            for line in f:
                line = line.strip()
                if line:
                    entries.append(LogEntry(**json.loads(line)))
        return entries
