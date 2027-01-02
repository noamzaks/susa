import json
import os
import shlex
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

from typing_extensions import override

from susa.core.deadline import Deadline
from susa.core.host import Host, resized
from susa.core.interface import BasicInterface
from susa.core.runner import AsyncProcess
from susa.kubernetes._entity import Entity as _Entity


class PodNotReadyError(Exception):
    pass


@dataclass(frozen=True)
class Pod(_Entity, Host):
    _RESOURCE: ClassVar[str] = "pods"

    setup_timeout: float = 600

    @property
    def node(self) -> str:
        return self._get("jsonpath={.spec.nodeName}")

    @override
    def create(self) -> None:
        super().create()

        try:
            self._wait_until_ready()
        except BaseException:
            self.destroy()
            raise

    def interface(self, name: str) -> BasicInterface:
        show = shlex.join(["ip", "-json", "address", "show", "dev", name])
        interface = json.loads(self.check(show))[0]
        ips = [
            address["local"]
            for address in interface["addr_info"]
            if address["family"] == "inet"
        ]

        return BasicInterface(
            _mac=interface["address"], _ip=ips[0] if ips else None, _name=name
        )

    @override
    def start(self, command: str) -> AsyncProcess:
        return self.host.start(self._exec("--stdin", command=command))

    @override
    def terminal(
        self, command: str, size: os.terminal_size | None = None
    ) -> AsyncProcess:
        if size is not None:
            command = resized(command, size)

        return self.host.terminal(self._exec("--stdin", "--tty", command=command), size)

    @override
    def upload(self, local: Path, remote: str, timeout: float | None = None) -> None:
        deadline = Deadline(timeout)
        with self.host.temporary_path(Path(remote).name) as staged:
            self.host.upload(local, staged, deadline.remaining())
            write = self._exec("--stdin", command=f"cat > {shlex.quote(remote)}")
            self.host.check(f"{write} < {shlex.quote(staged)}", deadline.remaining())

    @override
    def download(self, remote: str, local: Path, timeout: float | None = None) -> None:
        deadline = Deadline(timeout)
        with self.host.temporary_path(Path(remote).name) as staged:
            read = self._exec(command=f"cat < {shlex.quote(remote)}")
            self.host.check(f"{read} > {shlex.quote(staged)}", deadline.remaining())
            self.host.download(staged, local, deadline.remaining())

    def _wait_until_ready(self) -> None:
        deadline = Deadline(self.setup_timeout)
        ready = '{.status.conditions[?(@.type=="Ready")].status}'

        while self._get(f"jsonpath={ready}") != "True":
            if self._get("jsonpath={.status.phase}") in ("Failed", "Succeeded"):
                raise PodNotReadyError(self._kubectl("describe", self._reference))

            try:
                deadline.sleep(1)
            except TimeoutError as error:
                raise PodNotReadyError(
                    self._kubectl("describe", self._reference)
                ) from error

    def _exec(self, *options: str, command: str) -> str:
        return self._command(
            "exec", *options, self._reference, "--", "sh", "-c", command
        )
