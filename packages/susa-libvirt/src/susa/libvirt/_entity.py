import dataclasses
import shlex
from dataclasses import dataclass
from functools import cached_property
from xml.etree import ElementTree as ET

from typing_extensions import override

from susa.core.host import HOST, Host
from susa.core.serializable import JSONLike, Serializable


@dataclass(frozen=True)
class Entity(Serializable):
    xml: str
    uri: str
    host: Host = dataclasses.field(default_factory=HOST.get)

    @cached_property
    def _tree(self) -> ET.Element:
        return ET.fromstring(self.xml)

    @cached_property
    def _name(self) -> str:
        element = self._tree.find("name")
        assert element is not None and element.text is not None
        return element.text

    def _virsh(self, *args: str) -> str:
        return self.host.check(shlex.join(["virsh", "-c", self.uri, *args])).decode()

    def _virsh_with_xml(self, command: str) -> None:
        with self.host.temporary_path(f"{self._tree.tag}.xml") as xml:
            self.host.upload_bytes(self.xml.encode(), xml)
            self._virsh(command, xml)

    @override
    def __getstate__(self) -> JSONLike:
        return {"xml": self.xml, "uri": self.uri, "host": self.host.dump()}

    @override
    def __setstate__(self, state: JSONLike) -> None:
        assert isinstance(state, dict)
        object.__setattr__(self, "xml", state["xml"])
        object.__setattr__(self, "uri", state["uri"])
        object.__setattr__(self, "host", Serializable.load(state["host"]))
