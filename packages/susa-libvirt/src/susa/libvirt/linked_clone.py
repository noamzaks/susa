import shlex
from dataclasses import dataclass, field

from typing_extensions import override

from susa.core.host import HOST, Host
from susa.core.resource import Resource
from susa.core.serializable import JSONLike, Serializable


@dataclass(frozen=True)
class LinkedClone(Resource, Serializable):
    backing: str
    path: str
    format: str = "qcow2"
    backing_format: str = "qcow2"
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
                    "-F",
                    self.backing_format,
                    "-b",
                    self.backing,
                    self.path,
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

    @override
    def __getstate__(self) -> JSONLike:
        return {
            "backing": self.backing,
            "path": self.path,
            "format": self.format,
            "backing_format": self.backing_format,
            "host": self.host.dump(),
        }

    @override
    def __setstate__(self, state: JSONLike) -> None:
        assert isinstance(state, dict)
        object.__setattr__(self, "backing", state["backing"])
        object.__setattr__(self, "path", state["path"])
        object.__setattr__(self, "format", state["format"])
        object.__setattr__(self, "backing_format", state["backing_format"])
        object.__setattr__(self, "host", Serializable.load(state["host"]))
