import shlex
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from typing_extensions import override

from susa.container._host import ContainerHost
from susa.core.host import HOST, Host
from susa.core.paths import image_dir
from susa.core.resource import Resource
from susa.core.serializable import JSONLike, Serializable


@dataclass(frozen=True)
class Container(Resource, Serializable):
    _IMAGE = "susa:2"

    image: str = _IMAGE
    name: str = field(default_factory=lambda: str(uuid.uuid4()))
    privileged: bool = True
    args: tuple[str, ...] = ()
    host: Host = field(default_factory=HOST.get)

    @property
    def inside(self) -> Host:
        return ContainerHost(name=self.name, host=self.host)

    @override
    def create(self) -> None:
        if not self._image_exists():
            if self.image == Container._IMAGE:
                self._build_image()
            else:
                raise RuntimeError(
                    f"Cannot create container with non-existent image {self.image!r}"
                )

        self.host.check(
            shlex.join(
                [
                    "podman",
                    "--remote",
                    "create",
                    "--name",
                    self.name,
                    *self._mount_args(),
                    *self._privileged_args(),
                    *self.args,
                    self.image,
                ]
            )
        )

        try:
            self.host.check(shlex.join(["podman", "--remote", "start", self.name]))
            self.host.check(
                shlex.join(
                    ["podman", "--remote", "wait", "--condition=healthy", self.name]
                )
            )
        except BaseException:
            self.destroy()
            raise

    @override
    def destroy(self) -> None:
        self.host.check(
            shlex.join(["podman", "--remote", "rm", "--force", "--time=0", self.name])
        )

    def _mount_args(self) -> list[str]:
        images = str(image_dir())
        mounts = (
            (images, images),
            ("/var/cache/susa/capabilities", "/var/cache/libvirt/qemu/capabilities"),
        )
        return [
            f"--volume={source}:{target}"
            for source, target in mounts
            if self._exists(source)
        ]

    def _privileged_args(self) -> list[str]:
        if self.privileged:
            return ["--privileged"]

        return []

    def _exists(self, path: str) -> bool:
        return self._test(["test", "-e", path])

    def _image_exists(self) -> bool:
        return self._test(["podman", "--remote", "image", "exists", self.image])

    def _test(self, command: Sequence[str]) -> bool:
        result = self.host.run(shlex.join(command))

        if result.returncode == 1:
            return False

        result.check_returncode()
        return True

    def _build_image(self) -> None:
        with self.host.temporary_path("image") as context:
            self.host.check(shlex.join(["mkdir", context]))
            for file in (Path(__file__).parent / "image").iterdir():
                self.host.upload(file, f"{context}/{file.name}")

            self.host.check(
                shlex.join(
                    [
                        "podman",
                        "--remote",
                        "build",
                        "--quiet",
                        "--format=docker",
                        "--tag",
                        self.image,
                        context,
                    ]
                )
            )

    @override
    def __getstate__(self) -> JSONLike:
        return {
            "image": self.image,
            "name": self.name,
            "privileged": self.privileged,
            "args": list(self.args),
            "host": self.host.dump(),
        }

    @override
    def __setstate__(self, state: JSONLike) -> None:
        assert isinstance(state, dict)
        args = state["args"]
        assert isinstance(args, list)
        object.__setattr__(self, "image", state["image"])
        object.__setattr__(self, "name", state["name"])
        object.__setattr__(self, "privileged", state["privileged"])
        object.__setattr__(self, "args", tuple(args))
        object.__setattr__(self, "host", Serializable.load(state["host"]))
