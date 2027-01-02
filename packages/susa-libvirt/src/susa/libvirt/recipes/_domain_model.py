import string
from collections.abc import Sequence
from xml.etree import ElementTree as ET

from typing_extensions import Self

from susa.libvirt.recipes._utilities import random_name


class DomainModel:
    QEMU_NAMESPACE = "http://libvirt.org/schemas/domain/qemu/1.0"

    def __init__(
        self, type: str, arch: str, machine: str, name: str | None = None
    ) -> None:
        self.element = ET.Element("domain", type=type)

        ET.SubElement(self.element, "name").text = name or random_name()
        os = ET.SubElement(self.element, "os")
        kind = ET.SubElement(os, "type", arch=arch, machine=machine)
        kind.text = "hvm"
        ET.SubElement(self.element, "devices")

    def memory(self, size: int) -> Self:
        memory = ET.SubElement(self.element, "memory", unit="B")
        memory.text = str(size)

        return self

    def vcpus(self, count: int) -> Self:
        ET.SubElement(self.element, "vcpu").text = str(count)

        return self

    def cpu(self, model: str | None, features: Sequence[str]) -> Self:
        cpu = ET.SubElement(self.element, "cpu", mode="custom")
        if model is not None:
            ET.SubElement(cpu, "model").text = model

        for name in features:
            ET.SubElement(cpu, "feature", name=name, policy="require")

        return self

    def check_cpu(self) -> Self:
        self._child("cpu").set("check", "partial")

        return self

    def acpi(self) -> Self:
        features = ET.SubElement(self.element, "features")
        ET.SubElement(features, "acpi")

        return self

    def kernel(self, path: str) -> Self:
        ET.SubElement(self._child("os"), "kernel").text = path

        return self

    def initrd(self, path: str) -> Self:
        ET.SubElement(self._child("os"), "initrd").text = path

        return self

    def cmdline(self, text: str) -> Self:
        ET.SubElement(self._child("os"), "cmdline").text = text

        return self

    def bios_serial(self) -> Self:
        ET.SubElement(self._child("os"), "bios", useserial="yes")

        return self

    def efi(self) -> Self:
        os = self._child("os")
        os.set("firmware", "efi")

        return self

    def secure_boot(self, enabled: bool) -> Self:
        firmware = ET.SubElement(self._child("os"), "firmware")
        state = "yes" if enabled else "no"
        ET.SubElement(firmware, "feature", enabled=state, name="secure-boot")

        return self

    def disk(
        self, path: str, bus: str, device: str, address: dict[str, str] | None
    ) -> Self:
        prefixes = {"virtio": "vd", "ide": "hd"}

        prefix = prefixes.get(bus, "sd")
        taken = [
            target
            for target in self._child("devices").iterfind("disk/target")
            if target.attrib["dev"].startswith(prefix)
        ]
        target = prefix + string.ascii_lowercase[len(taken)]

        disk = ET.SubElement(self._child("devices"), "disk", type="file", device=device)
        ET.SubElement(disk, "driver", name="qemu", type="qcow2")
        ET.SubElement(disk, "source", file=path)
        ET.SubElement(disk, "target", dev=target, bus=bus)
        if address is not None:
            ET.SubElement(disk, "address", address)

        return self

    def boot_disk(self, path: str) -> Self:
        disk = self._child(f"devices/disk/source[@file='{path}']/..")
        ET.SubElement(disk, "boot", order="1")

        return self

    def interface(
        self, mac: str, network: str, model: str, address: dict[str, str] | None
    ) -> Self:
        interface = ET.SubElement(self._child("devices"), "interface", type="network")
        ET.SubElement(interface, "mac", address=mac)
        ET.SubElement(interface, "source", network=network)
        ET.SubElement(interface, "model", type=model)
        if address is not None:
            ET.SubElement(interface, "address", address)

        return self

    def serial(self) -> Self:
        ET.SubElement(self._child("devices"), "serial", type="pty")

        return self

    def guest_agent(self) -> Self:
        channel = ET.SubElement(self._child("devices"), "channel", type="unix")
        ET.SubElement(channel, "target", type="virtio", name="org.qemu.guest_agent.0")

        return self

    def rng(self, model: str) -> Self:
        rng = ET.SubElement(self._child("devices"), "rng", model=model)
        ET.SubElement(rng, "backend", model="random").text = "/dev/urandom"

        return self

    def tpm(self, model: str, version: str) -> Self:
        tpm = ET.SubElement(self._child("devices"), "tpm", model=model)
        ET.SubElement(tpm, "backend", type="emulator", version=version)

        return self

    def silent_audio(self) -> Self:
        commandline = ET.SubElement(
            self.element, f"{{{DomainModel.QEMU_NAMESPACE}}}commandline"
        )
        for argument in ["-audio", "none"]:
            ET.SubElement(
                commandline, f"{{{DomainModel.QEMU_NAMESPACE}}}arg", value=argument
            )

        return self

    def build(self) -> str:
        ET.indent(self.element)
        return ET.tostring(self.element, encoding="unicode")

    def _child(self, path: str) -> ET.Element:
        element = self.element.find(path)
        assert element is not None
        return element
