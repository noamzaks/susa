import string
from typing import Self
from xml.etree import ElementTree as ET

from susa.libvirt._recipes.utilities import random_name


class DomainModel:
    def __init__(self, arch: str, machine: str, name: str | None = None) -> None:
        self.element = ET.Element("domain")

        self.element.set("type", "kvm")
        ET.SubElement(self.element, "name").text = name or random_name()
        os = ET.SubElement(self.element, "os")
        kind = ET.SubElement(os, "type", arch=arch, machine=machine)
        kind.text = "hvm"
        ET.SubElement(self.element, "devices")

    def memory(self, gibibytes: int) -> Self:
        memory = ET.SubElement(self.element, "memory", unit="GiB")
        memory.text = str(gibibytes)

        return self

    def cpu(self, count: int) -> Self:
        ET.SubElement(self.element, "vcpu").text = str(count)

        return self

    def acpi(self) -> Self:
        features = ET.SubElement(self.element, "features")
        ET.SubElement(features, "acpi")

        return self

    def efi(self) -> Self:
        os = self._child("os")
        os.set("firmware", "efi")

        return self

    def disk(self, path: str, bus: str) -> Self:
        prefixes = {"virtio": "vd", "ide": "hd"}

        prefix = prefixes.get(bus, "sd")
        taken = [
            target
            for target in self._child("devices").iterfind("disk/target")
            if target.attrib["dev"].startswith(prefix)
        ]
        target = prefix + string.ascii_lowercase[len(taken)]

        disk = ET.SubElement(self._child("devices"), "disk", type="file", device="disk")
        ET.SubElement(disk, "driver", name="qemu", type="qcow2")
        ET.SubElement(disk, "source", file=path)
        ET.SubElement(disk, "target", dev=target, bus=bus)

        return self

    def interface(self, mac: str, network: str, model: str) -> Self:
        interface = ET.SubElement(self._child("devices"), "interface", type="network")
        ET.SubElement(interface, "mac", address=mac)
        ET.SubElement(interface, "source", network=network)
        ET.SubElement(interface, "model", type=model)

        return self

    def serial(self) -> Self:
        ET.SubElement(self._child("devices"), "serial", type="pty")

        return self

    def build(self) -> str:
        ET.indent(self.element)
        return ET.tostring(self.element, encoding="unicode")

    def _child(self, path: str) -> ET.Element:
        element = self.element.find(path)
        assert element is not None
        return element
