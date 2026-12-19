import os
import shlex
from dataclasses import dataclass, field
from pathlib import Path

from typing_extensions import override

from susa.core.deadline import Deadline
from susa.core.host import HOST, Host
from susa.core.runner import AsyncProcess
from susa.core.serializable import JSONLike, Serializable


@dataclass(frozen=True)
class ContainerHost(Host):
    name: str
    host: Host = field(default_factory=HOST.get)

    @override
    def start(self, command: str) -> AsyncProcess:
        return self.host.start(
            shlex.join(
                [
                    "podman",
                    "--remote",
                    "exec",
                    "--interactive",
                    self.name,
                    "sh",
                    "-c",
                    command,
                ],
            )
        )

    @override
    def terminal(
        self, command: str, size: os.terminal_size | None = None
    ) -> AsyncProcess:
        return self.host.terminal(
            shlex.join(
                [
                    "podman",
                    "--remote",
                    "exec",
                    "--interactive",
                    "--tty",
                    self.name,
                    "sh",
                    "-c",
                    command,
                ],
            ),
            size,
        )

    @override
    def upload(self, local: Path, remote: str, timeout: float | None = None) -> None:
        deadline = Deadline(timeout)
        with self.host.temporary_path(Path(remote).name) as staged:
            self.host.upload(local, staged, deadline.remaining())
            self.host.check(
                shlex.join(
                    ["podman", "--remote", "cp", staged, f"{self.name}:{remote}"]
                ),
                deadline.remaining(),
            )

    @override
    def download(self, remote: str, local: Path, timeout: float | None = None) -> None:
        deadline = Deadline(timeout)
        with self.host.temporary_path(Path(remote).name) as staged:
            self.host.check(
                shlex.join(
                    ["podman", "--remote", "cp", f"{self.name}:{remote}", staged]
                ),
                deadline.remaining(),
            )
            self.host.download(staged, local, deadline.remaining())

    @override
    def __getstate__(self) -> JSONLike:
        return {"name": self.name, "host": self.host.dump()}

    @override
    def __setstate__(self, state: JSONLike) -> None:
        assert isinstance(state, dict)
        object.__setattr__(self, "name", state["name"])
        object.__setattr__(self, "host", Serializable.load(state["host"]))
