import fcntl
import itertools as it
import json
import os
import tempfile
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from susa.core.paths import sessions_dir
from susa.core.serializable import JSONLike, Serializable


@dataclass(frozen=True)
class Session:
    name: str

    @property
    def exists(self) -> bool:
        return self._path.exists()

    @contextmanager
    def lock(self) -> Generator[None]:
        with self._lock_path.open("w") as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield

    @property
    def keys(self) -> Sequence[str]:
        dumps: dict[str, JSONLike] = json.loads(self._path.read_text())
        return list(dumps)

    def load(self) -> Mapping[str, Serializable]:
        dumps: dict[str, JSONLike] = json.loads(self._path.read_text())
        return {key: Serializable.load(value) for key, value in dumps.items()}

    def dump(self, objects: Mapping[str, Serializable]) -> None:
        dumps = {key: value.dump() for key, value in objects.items()}
        self._partial_path.write_text(json.dumps(dumps))
        self._partial_path.replace(self._path)

    def delete(self) -> None:
        self._path.unlink()
        self._lock_path.unlink(missing_ok=True)

    @staticmethod
    @contextmanager
    def create(base: str | None = None) -> "Generator[Session]":
        if base is None:
            base = Path.cwd().name

        for number in it.count(1):
            candidate = Session(f"{base}-{number}")
            try:
                candidate._reserve()
            except FileExistsError:
                continue

            try:
                yield candidate
            finally:
                candidate.delete()
            return

    @staticmethod
    def all() -> list["Session"]:
        return [Session(path.stem) for path in sorted(sessions_dir().glob("*.json"))]

    def _reserve(self) -> None:
        with tempfile.NamedTemporaryFile(
            "w", dir=sessions_dir(), suffix=".partial"
        ) as reserved:
            reserved.write(json.dumps({}))
            reserved.flush()
            os.link(reserved.name, self._path)

    @property
    def _path(self) -> Path:
        return sessions_dir() / f"{self.name}.json"

    @property
    def _partial_path(self) -> Path:
        return self._path.with_suffix(".partial")

    @property
    def _lock_path(self) -> Path:
        return self._path.with_suffix(".lock")
