import os
import shlex
import shutil
import signal
import stat
import subprocess
import tempfile
from abc import ABC
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from typing_extensions import override

from susa.core.runner import AsyncProcess, AsyncTerminalRunner
from susa.core.serializable import Serializable, SerializableDataclass
from susa.core.transferrer import Transferrer
from susa.core.variable import ObjectEnvironmentVariable


class Host(AsyncTerminalRunner, Transferrer, Serializable, ABC):
    @property
    def state_dir(self) -> str:
        command = 'echo "${XDG_STATE_HOME:-$HOME/.local/state}/susa"'
        return self.check(command).decode().strip()

    @contextmanager
    def temporary_path(self, name: str) -> Generator[str, None, None]:
        directory = self.check("mktemp -d").decode().strip()
        try:
            self.check(shlex.join(["chmod", "a+x", directory]))
            yield f"{directory}/{name}"
        finally:
            self.check(shlex.join(["rm", "-rf", directory]))


def resized(command: str, size: os.terminal_size) -> str:
    resize = shlex.join(["stty", "rows", str(size.lines), "cols", str(size.columns)])
    return f"{resize} && exec sh -c {shlex.quote(command)}"


class LocalProcess(AsyncProcess):
    def __init__(self, command: str, process: subprocess.Popen[bytes]) -> None:
        self._command = command
        self._process = process

    @property
    @override
    def command(self) -> str:
        return self._command

    @property
    @override
    def stdin(self) -> IO[bytes]:
        assert self._process.stdin is not None
        return self._process.stdin

    @property
    @override
    def stdout(self) -> IO[bytes]:
        assert self._process.stdout is not None
        return self._process.stdout

    @property
    @override
    def stderr(self) -> IO[bytes]:
        assert self._process.stderr is not None
        return self._process.stderr

    @override
    def poll(self) -> int | None:
        return self._process.poll()

    @override
    def wait(self, timeout: float | None = None) -> int:
        return self._process.wait(timeout)

    @override
    def kill(self) -> None:
        if self._process.returncode is None:
            os.killpg(self._process.pid, signal.SIGKILL)


@dataclass(frozen=True)
class LocalHost(Host, SerializableDataclass):
    @override
    def start(self, command: str) -> AsyncProcess:
        process = subprocess.Popen(
            [
                "setpriv",
                "--pdeathsig",
                "KILL",
                "sh",
                "-c",
                command,
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            bufsize=0,
            start_new_session=True,
        )
        return LocalProcess(command, process)

    @override
    def terminal(
        self, command: str, size: os.terminal_size | None = None
    ) -> AsyncProcess:
        if size is not None:
            command = resized(command, size)

        return self.start(
            shlex.join(
                [
                    "script",
                    "--quiet",
                    "--return",
                    "--flush",
                    "--command",
                    command,
                    "/dev/null",
                ]
            )
        )

    @override
    def upload(self, local: Path, remote: str, timeout: float | None = None) -> None:
        shutil.copyfile(local, remote)

    @override
    def download(self, remote: str, local: Path, timeout: float | None = None) -> None:
        shutil.copyfile(remote, local)

    @override
    @contextmanager
    def temporary_path(self, name: str) -> Generator[str, None, None]:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            path.chmod(path.stat().st_mode | stat.S_IXGRP | stat.S_IXOTH)
            yield str(path / name)


HOST = ObjectEnvironmentVariable[Host]("SUSA_HOST", default=LocalHost())
