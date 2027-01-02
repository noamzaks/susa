import dataclasses
import json
import shlex
from dataclasses import dataclass
from functools import cached_property
from typing import Any, ClassVar

from typing_extensions import override

from susa.core.host import HOST, Host
from susa.core.resource import Resource
from susa.core.serializable import SerializableDataclass


@dataclass(frozen=True)
class Entity(SerializableDataclass, Resource):
    _RESOURCE: ClassVar[str]

    manifest: str
    context: str
    host: Host = dataclasses.field(default_factory=HOST.get)

    @property
    def exists(self) -> bool:
        return self._get("name", "--ignore-not-found") != ""

    @override
    def create(self) -> None:
        with self.host.temporary_path("manifest.json") as path:
            self.host.upload_bytes(self.manifest.encode(), path)
            try:
                self._kubectl("create", "-f", path)
            except KeyboardInterrupt:
                self.destroy()
                raise

    @override
    def destroy(self) -> None:
        self._kubectl("delete", self._reference, "--ignore-not-found")

    @cached_property
    def _tree(self) -> dict[str, Any]:
        tree: dict[str, Any] = json.loads(self.manifest)
        return tree

    @property
    def _reference(self) -> str:
        return f"{self._RESOURCE}/{self._tree['metadata']['name']}"

    def _get(self, output: str, *args: str) -> str:
        return self._kubectl("get", self._reference, f"--output={output}", *args)

    def _kubectl(self, *args: str) -> str:
        return self.host.check(self._command(*args)).decode()

    def _command(self, *args: str) -> str:
        namespace = self._tree["metadata"]["namespace"]
        options = [f"--context={self.context}", f"--namespace={namespace}"]
        return shlex.join(["kubectl", *options, *args])
