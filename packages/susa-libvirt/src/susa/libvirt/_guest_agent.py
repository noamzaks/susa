import base64
import json
import shlex
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from typing_extensions import override

from susa.core.deadline import Deadline
from susa.core.host import HOST, Host
from susa.core.runner import Runner, RunnerError
from susa.core.serializable import JSONLike, Serializable
from susa.core.transferrer import Transferrer


@dataclass(frozen=True)
class GuestAgent(Runner, Transferrer, Serializable):
    UPLOAD_CHUNK_SIZE = 1 << 14
    DOWNLOAD_CHUNK_SIZE = 1 << 20

    uri: str
    name: str
    host: Host = field(default_factory=HOST.get)

    @override
    def run(
        self, command: str, timeout: float | None = None
    ) -> subprocess.CompletedProcess[bytes]:
        try:
            return self._run(command, Deadline(timeout))
        except (TimeoutError, subprocess.TimeoutExpired) as error:
            assert timeout is not None
            raise subprocess.TimeoutExpired(command, timeout) from error
        except subprocess.CalledProcessError as error:
            raise RunnerError(command) from error

    def _run(
        self, command: str, deadline: Deadline
    ) -> subprocess.CompletedProcess[bytes]:
        started = self._request(
            "guest-exec",
            {"path": "/bin/sh", "arg": ["-c", command], "capture-output": True},
            deadline,
        )

        pid: int = started["pid"]
        while True:
            status = self._request("guest-exec-status", {"pid": pid}, deadline)
            if status["exited"]:
                return subprocess.CompletedProcess(
                    command,
                    status["exitcode"] if "exitcode" in status else -status["signal"],
                    base64.b64decode(status.get("out-data", "")),
                    base64.b64decode(status.get("err-data", "")),
                )

            deadline.sleep(0.1)

    @override
    def upload(self, local: Path, remote: str, timeout: float | None = None) -> None:
        deadline = Deadline(timeout)
        handle = self._request(
            "guest-file-open", {"path": remote, "mode": "w"}, deadline
        )
        try:
            with local.open("rb") as file:
                while chunk := file.read(GuestAgent.UPLOAD_CHUNK_SIZE):
                    encoded = base64.b64encode(chunk).decode()
                    written = self._request(
                        "guest-file-write",
                        {"handle": handle, "buf-b64": encoded},
                        deadline,
                    )
                    assert written["count"] == len(chunk), written
        finally:
            self._request("guest-file-close", {"handle": handle}, deadline)

    @override
    def download(self, remote: str, local: Path, timeout: float | None = None) -> None:
        deadline = Deadline(timeout)
        handle = self._request(
            "guest-file-open", {"path": remote, "mode": "r"}, deadline
        )
        try:
            with local.open("wb") as file:
                while True:
                    read = self._request(
                        "guest-file-read",
                        {"handle": handle, "count": GuestAgent.DOWNLOAD_CHUNK_SIZE},
                        deadline,
                    )
                    file.write(base64.b64decode(read["buf-b64"]))
                    if read["eof"]:
                        break
        finally:
            self._request("guest-file-close", {"handle": handle}, deadline)

    def _request(
        self, name: str, arguments: dict[str, JSONLike], deadline: Deadline
    ) -> Any:
        response = self.host.check(
            self._agent_command(name, arguments), deadline.remaining()
        )
        return json.loads(response)["return"]

    def _agent_command(self, name: str, arguments: dict[str, JSONLike]) -> str:
        message = json.dumps({"execute": name, "arguments": arguments})
        return shlex.join(
            [
                "virsh",
                "-c",
                self.uri,
                "qemu-agent-command",
                self.name,
                message,
            ]
        )

    @override
    def __getstate__(self) -> JSONLike:
        return {"uri": self.uri, "name": self.name, "host": self.host.dump()}

    @override
    def __setstate__(self, state: JSONLike) -> None:
        assert isinstance(state, dict)
        object.__setattr__(self, "uri", state["uri"])
        object.__setattr__(self, "name", state["name"])
        object.__setattr__(self, "host", Serializable.load(state["host"]))
