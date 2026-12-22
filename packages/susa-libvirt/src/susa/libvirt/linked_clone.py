import shlex
from dataclasses import dataclass, field

from typing_extensions import override

from susa.core.host import HOST, Host
from susa.core.resource import Resource
from susa.core.serializable import SerializableDataclass


@dataclass(frozen=True)
class LinkedClone(Resource, SerializableDataclass):
    backing: str
    path: str
    format: str = "qcow2"
    backing_format: str = "qcow2"
    host: Host = field(default_factory=HOST.get)
    size: int | None = None

    @override
    def create(self) -> None:
        size = [] if self.size is None else [str(self.size)]

        self.host.check(
            shlex.join(
                [
                    "qemu-img",
                    "create",
                    "-q",
                    "-f",
                    self.format,
                    "-F",
                    self.backing_format,
                    "-b",
                    self.backing,
                    self.path,
                    *size,
                ]
            )
        )

    @override
    def destroy(self) -> None:
        self.host.check(shlex.join(["rm", self.path]))

    def commit(self, path: str | None = None) -> None:
        if path is None:
            self.host.check(
                shlex.join(["qemu-img", "commit", "-q", "-f", self.format, self.path])
            )
            return

        self.host.check(
            shlex.join(
                [
                    "qemu-img",
                    "convert",
                    "-q",
                    "-f",
                    self.format,
                    "-O",
                    self.backing_format,
                    self.path,
                    path,
                ]
            )
        )
