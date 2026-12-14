import shlex
from dataclasses import dataclass
from functools import cached_property

from typing_extensions import override

from susa.core.resource import Resource
from susa.core.runner import ProcessIO
from susa.core.serializable import JSONLike
from susa.core.sniff import Sniffable
from susa.core.stream import read_until
from susa.libvirt._entity import Entity as _Entity


@dataclass(frozen=True)
class Network(_Entity, Resource, Sniffable):
    listen_timeout: float | None = None

    @property
    def exists(self) -> bool:
        return self._name in self._virsh("net-list", "--all", "--name").splitlines()

    @override
    def create(self) -> None:
        self._virsh_with_xml("net-create")

    @override
    def destroy(self) -> None:
        self._virsh("net-destroy", self._name)

    @override
    def sniffer(self) -> ProcessIO:
        process = self.host.start(
            shlex.join(["tcpdump", "-i", self._bridge, "-U", "-w", "-"])
        )
        sniffer = ProcessIO(process)

        try:
            read_until(process.stderr, b"listening on", self.listen_timeout)
        except BaseException:
            sniffer.close()
            raise

        return sniffer

    @cached_property
    def ips(self) -> dict[str, str]:
        return {
            host.attrib["mac"].lower(): host.attrib["ip"]
            for host in self._tree.iterfind("ip/dhcp/host")
            if "mac" in host.attrib
        }

    @override
    def __getstate__(self) -> JSONLike:
        state = super().__getstate__()
        assert isinstance(state, dict)
        return {**state, "listen_timeout": self.listen_timeout}

    @override
    def __setstate__(self, state: JSONLike) -> None:
        super().__setstate__(state)
        assert isinstance(state, dict)
        object.__setattr__(self, "listen_timeout", state["listen_timeout"])

    @cached_property
    def _bridge(self) -> str:
        bridge = self._tree.find("bridge")
        assert bridge is not None
        return bridge.attrib["name"]
