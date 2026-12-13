import subprocess
import tempfile
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from xml.etree import ElementTree as ET


@dataclass(frozen=True)
class Entity:
    xml: str
    uri: str

    @cached_property
    def _tree(self) -> ET.Element:
        return ET.fromstring(self.xml)

    @cached_property
    def _name(self) -> str:
        element = self._tree.find("name")
        assert element is not None and element.text is not None
        return element.text

    def _virsh(self, *args: str | Path) -> str:
        r = subprocess.run(
            ["virsh", "-c", self.uri, *args],
            text=True,
            capture_output=True,
            check=False,
        )

        r.check_returncode()

        return r.stdout

    def _virsh_with_xml(self, command: str) -> None:
        with tempfile.TemporaryDirectory() as directory:
            xml = Path(directory) / f"{self._tree.tag}.xml"
            xml.write_text(self.xml)
            self._virsh(command, xml)
