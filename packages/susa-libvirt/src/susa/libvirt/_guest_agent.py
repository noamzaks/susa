import base64
import json
import shlex
import subprocess
from dataclasses import dataclass, field

from typing_extensions import override

from susa.core.deadline import Deadline
from susa.core.host import HOST, Host
from susa.core.runner import Runner, RunnerError
from susa.core.serializable import JSONLike, Serializable


@dataclass(frozen=True)
class GuestAgent(Runner, Serializable):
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
        started = self.host.check(
            self._agent_command(
                "guest-exec",
                {
                    "path": "/bin/sh",
                    "arg": ["-c", command],
                    "capture-output": True,
                },
            ),
            deadline.remaining(),
        )

        pid: int = json.loads(started)["return"]["pid"]
        while True:
            response = self.host.check(
                self._agent_command("guest-exec-status", {"pid": pid}),
                deadline.remaining(),
            )
            status = json.loads(response)["return"]
            if status["exited"]:
                return subprocess.CompletedProcess(
                    command,
                    status["exitcode"] if "exitcode" in status else -status["signal"],
                    base64.b64decode(status.get("out-data", "")),
                    base64.b64decode(status.get("err-data", "")),
                )

            deadline.sleep(0.1)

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
