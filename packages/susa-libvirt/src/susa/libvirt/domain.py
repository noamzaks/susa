import shlex
import time
import uuid
from collections.abc import Sequence
from subprocess import CalledProcessError
from xml.etree import ElementTree as ET

from typing_extensions import override

from susa.core.interface import Addressable, BasicInterface, Interface
from susa.core.keyboard import Key, KeyPressable
from susa.core.power import Powerable
from susa.core.resource import Resource
from susa.core.runner import ProcessIO
from susa.core.serial import SerialAccessible
from susa.core.snapshot import Snapshottable
from susa.libvirt._entity import Entity as _Entity
from susa.libvirt._guest_agent import GuestAgent
from susa.libvirt.network import Network
from susa.libvirt.snapshot import Snapshot


class Domain(
    _Entity,
    Resource,
    KeyPressable,
    Snapshottable,
    Powerable,
    SerialAccessible,
    Addressable,
):
    @property
    def exists(self) -> bool:
        return self._name in self._virsh("list", "--all", "--name").splitlines()

    @property
    def guest_agent(self) -> GuestAgent:
        return GuestAgent(uri=self.uri, name=self._name, host=self.host)

    @override
    def create(self) -> None:
        self._virsh_with_xml("define")

        try:
            self.power_on()
        except BaseException:
            self._undefine()
            raise

    @override
    def destroy(self) -> None:
        if self.is_powered_on:
            try:
                self.power_off()
            except CalledProcessError:
                assert not self.is_powered_on

        self._undefine()

    @property
    @override
    def is_powered_on(self) -> bool:
        return self._name in self._virsh("list", "--name").splitlines()

    @override
    def power_on(self) -> None:
        self._virsh("start", self._name)

    @override
    def power_off(self) -> None:
        self._virsh("destroy", self._name)

    @override
    def press(self, keys: Sequence[Key], hold_time: float = 0.1) -> None:
        self._virsh(
            "send-key",
            self._name,
            "--codeset",
            "linux",
            "--holdtime",
            str(round(hold_time * 1000)),
            *[str(key.value) for key in keys],
        )

        time.sleep(hold_time)

    @override
    def snapshot(self) -> Snapshot:
        return Snapshot(
            xml=f"<domainsnapshot><name>{uuid.uuid4()}</name></domainsnapshot>",
            uri=self.uri,
            host=self.host,
            _domain=self._name,
        )

    @override
    def serial(self) -> ProcessIO:
        return ProcessIO(
            self.host.start(
                shlex.join(
                    [
                        "script",
                        "-qfec",
                        shlex.join(
                            [
                                "virsh",
                                "-q",
                                "-c",
                                self.uri,
                                "console",
                                "--force",
                                self._name,
                            ]
                        ),
                        "/dev/null",
                    ]
                )
            )
        )

    @property
    @override
    def interfaces(self) -> list[Interface]:
        return [
            self._interface(element)
            for element in self._tree.iterfind("devices/interface")
        ]

    def _interface(self, element: ET.Element) -> Interface:
        mac = element.find("mac")
        assert mac is not None
        address = mac.attrib["address"].lower()

        source = element.find("source")
        if element.get("type") != "network" or source is None:
            return BasicInterface(_mac=address, _ip=None)

        network = Network(
            xml=self._virsh("net-dumpxml", source.attrib["network"]),
            uri=self.uri,
            host=self.host,
        )
        return BasicInterface(_mac=address, _ip=network.ips.get(address))

    def _undefine(self) -> None:
        self._virsh("undefine", "--nvram", "--snapshots-metadata", self._name)
