import dataclasses
import shlex
from dataclasses import dataclass
from functools import cached_property
from xml.etree import ElementTree as ET

from susa.core.host import HOST, Host
from susa.core.serializable import SerializableDataclass


@dataclass(frozen=True)
class Entity(SerializableDataclass):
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

    def _virsh_with_xml(self, *args: str) -> None:
        with self.host.temporary_path(f"{self._tree.tag}.xml") as xml:
            self.host.upload_bytes(self.xml.encode(), xml)
            self._virsh(*args, xml)
