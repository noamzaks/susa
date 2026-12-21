import shlex
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import IO

from typing_extensions import override

from susa.core.host import HOST, Host
from susa.core.runner import ProcessIO
from susa.core.serializable import SerializableDataclass


class SerialAccessible(ABC):
    @abstractmethod
    def serial(self) -> IO[bytes]: ...


@dataclass(frozen=True)
class SerialDevice(SerialAccessible, SerializableDataclass):
    path: str
    baud_rate: int = 115200
    host: Host = field(default_factory=HOST.get)

    @override
    def serial(self) -> ProcessIO:
        self.host.check(
            shlex.join(
                ["stty", "-F", self.path, "raw", "-echo", "clocal", str(self.baud_rate)]
            )
        )

        path = self.path.replace(":", "\\:")
        return ProcessIO(
            self.host.start(shlex.join(["socat", "-", f"OPEN:{path},noctty"]))
        )
