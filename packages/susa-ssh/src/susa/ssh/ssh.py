import logging
import os
import shlex
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path
from subprocess import CalledProcessError
from typing import Final, Literal

from typing_extensions import override

from susa.core.deadline import Deadline
from susa.core.host import HOST, Host
from susa.core.resource import Resource
from susa.core.runner import AsyncProcess, process_wait_until
from susa.core.serializable import JSONLike, Serializable


@dataclass
class SSH(Host, Resource):
    hostname: Final[str]
    port: Final[int | None] = None
    username: Final[str | None] = None
    password: Final[str | None] = None
    transferrer_protocol: Final[Literal["scp", "sftp"]] = "scp"
    setup_timeout: Final[float | None] = None
    host: Final[Host] = field(default_factory=HOST.get)
    _control_path: str | None = field(
        default=None, init=False, repr=False, compare=False
    )
    _stack: ExitStack | None = field(
        default=None, init=False, repr=False, compare=False
    )

    @override
    def create(self) -> None:
        deadline = Deadline(self.setup_timeout)

        while True:
            try:
                self._start_master(deadline.remaining())
                return
            except CalledProcessError as error:
                logging.debug(f"Failed starting the master SSH connection: {error!r}")
                deadline.sleep(0.1)

    @override
    def destroy(self) -> None:
        assert self._stack is not None
        self._stack.close()
        self._stack = None
        self._control_path = None

    @override
    def start(self, command: str) -> AsyncProcess:
        return self.host.start(self._command("ssh", self._destination, command))

    @override
    def terminal(
        self, command: str, size: os.terminal_size | None = None
    ) -> AsyncProcess:
        return self.host.terminal(
            self._command("ssh", "-t", self._destination, command), size
        )

    @override
    def upload(self, local: Path, remote: str, timeout: float | None = None) -> None:
        deadline = Deadline(timeout)
        with self.host.temporary_path(Path(remote).name) as staged:
            self.host.upload(local, staged, deadline.remaining())
            self._scp(staged, self._remote(remote), deadline.remaining())

    @override
    def download(self, remote: str, local: Path, timeout: float | None = None) -> None:
        deadline = Deadline(timeout)
        with self.host.temporary_path(Path(remote).name) as staged:
            self._scp(self._remote(remote), staged, deadline.remaining())
            self.host.download(staged, local, deadline.remaining())

    @property
    def _destination(self) -> str:
        if self.username is None:
            return self.hostname

        return f"{self.username}@{self.hostname}"

    def _command(self, program: str, *arguments: str) -> str:
        command = [
            program,
            "-oStrictHostKeyChecking=no",
            "-oUserKnownHostsFile=/dev/null",
            "-oLogLevel=ERROR",
        ]
        if self.port is not None:
            command.append(f"-oPort={self.port}")
        if self._control_path is not None:
            command.append(f"-oControlPath={self._control_path}")

        command.extend(arguments)

        if self.password is not None:
            command = ["sshpass", "-p", self.password, *command]

        return shlex.join(command)

    def _remote(self, path: str) -> str:
        if self.transferrer_protocol == "scp":
            path = shlex.quote(path)

        return f"{self._destination}:{path}"

    def _scp(self, source: str, target: str, timeout: float | None) -> None:
        legacy = ["-O", "-T"] if self.transferrer_protocol == "scp" else []
        self.host.check(self._command("scp", *legacy, source, target), timeout)

    def _start_master(self, timeout: float | None) -> None:
        with ExitStack() as stack:
            control_path = stack.enter_context(self.host.temporary_path("ssh"))
            process = self.host.start(
                self._command(
                    "ssh",
                    "-M",
                    f"-oControlPath={control_path}",
                    self._destination,
                    "echo ready; cat",
                )
            )
            stack.callback(process.kill_and_complete)
            process_wait_until(process, b"ready", timeout)

            self._control_path = control_path
            self._stack = stack.pop_all()

    @override
    def __getstate__(self) -> JSONLike:
        return {
            "hostname": self.hostname,
            "port": self.port,
            "username": self.username,
            "password": self.password,
            "transferrer_protocol": self.transferrer_protocol,
            "setup_timeout": self.setup_timeout,
            "host": self.host.dump(),
            "control_path": self._control_path,
        }

    @override
    def __setstate__(self, state: JSONLike) -> None:
        assert isinstance(state, dict)
        object.__setattr__(self, "hostname", state["hostname"])
        object.__setattr__(self, "port", state["port"])
        object.__setattr__(self, "username", state["username"])
        object.__setattr__(self, "password", state["password"])
        object.__setattr__(self, "transferrer_protocol", state["transferrer_protocol"])
        object.__setattr__(self, "setup_timeout", state["setup_timeout"])
        object.__setattr__(self, "host", Serializable.load(state["host"]))
        object.__setattr__(self, "_control_path", state["control_path"])
        object.__setattr__(self, "_stack", None)
