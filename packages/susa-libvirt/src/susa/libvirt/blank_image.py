import shlex
from dataclasses import dataclass, field

from typing_extensions import override

from susa.core.host import HOST, Host
from susa.core.resource import Resource
from susa.core.serializable import SerializableDataclass


@dataclass(frozen=True)
class BlankImage(Resource, SerializableDataclass):
    path: str
    size: int
    format: str = "qcow2"
    host: Host = field(default_factory=HOST.get)

    @override
    def create(self) -> None:
        self.host.check(
            shlex.join(
                [
                    "qemu-img",
                    "create",
                    "-q",
                    "-f",
                    self.format,
                    self.path,
                    str(self.size),
                ]
            )
        )

    @override
    def destroy(self) -> None:
        self.host.check(shlex.join(["rm", self.path]))
