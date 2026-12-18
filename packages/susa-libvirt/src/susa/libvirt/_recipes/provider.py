import random
import shlex
from collections.abc import Generator, Mapping, Sequence
from contextlib import AbstractContextManager, ExitStack, contextmanager
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
from typing import Annotated, ClassVar

import pydantic
from typing_extensions import override

from susa.core.host import Host
from susa.core.interface import BasicInterface
from susa.core.paths import image_dir
from susa.core.serializable import Serializable
from susa.core.subnet import SubnetReservation
from susa.libvirt._recipes.domain_model import DomainModel
from susa.libvirt._recipes.network_model import NetworkModel
from susa.libvirt._recipes.utilities import random_name
from susa.libvirt.domain import Domain as DomainEntity
from susa.libvirt.linked_clone import LinkedClone
from susa.libvirt.network import Network as NetworkEntity
from susa.recipes import RecipeProvider as BaseRecipeProvider


class _Model(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid", frozen=True)


class Network(_Model):
    model_config = pydantic.ConfigDict(title="Network")

    nat: bool = pydantic.Field(
        default=False,
        title="NAT",
        description="Connect the network to the host's network with NAT.",
    )
    subnet: IPv4Network | None = pydantic.Field(
        default=None,
        title="Subnet",
        description="The network's subnet (defaults to a free reserved subnet).",
    )


class Disk(_Model):
    model_config = pydantic.ConfigDict(title="Disk")

    image: str = pydantic.Field(
        title="Image",
        description="The image's path in the images directory.",
    )


class Interface(_Model):
    model_config = pydantic.ConfigDict(title="Interface")

    network: str = pydantic.Field(
        title="Network",
        description="The name of the network this interface is connected to.",
    )
    mac_prefix: Annotated[
        str,
        pydantic.StringConstraints(
            to_lower=True,
            pattern=r"^[0-9A-Fa-f][02468ACEace](:[0-9A-Fa-f]{2}){0,5}$",
        ),
    ] = pydantic.Field(
        default="52:54:00",
        title="MAC prefix",
        description="The start of the interface's MAC, the rest is random.",
    )
    ip: IPv4Address | None = pydantic.Field(
        default=None,
        title="IP",
        description="The interface's IP (defaults to a free IP in the network's subnet).",
    )

    def mac(self) -> str:
        octets = 6

        prefix = self.mac_prefix.split(":")
        suffix = [f"{octet:02x}" for octet in random.randbytes(octets - len(prefix))]
        return ":".join([*prefix, *suffix])


class DomainDisk(_Model):
    model_config = pydantic.ConfigDict(title="Domain Disk")

    bus: str = pydantic.Field(
        title="Bus", description="The bus through which the disk is connected."
    )


class DomainInterface(_Model):
    model_config = pydantic.ConfigDict(title="Domain Interface")

    model: str = pydantic.Field(
        title="Model", description="The model of the interface."
    )


class Domain(_Model):
    model_config = pydantic.ConfigDict(title="Domain")

    arch: str = pydantic.Field(
        title="Architecture", description="The guest's architecture."
    )
    machine: str = pydantic.Field(title="Machine", description="The machine type.")
    memory: int = pydantic.Field(title="Memory", description="Memory in GiB.")
    cpus: int = pydantic.Field(
        default=1, title="CPUs", description="The number of virtual CPUs."
    )
    efi: bool = pydantic.Field(
        default=False, title="EFI", description="Boot with EFI firmware."
    )
    disks: dict[str, DomainDisk] = pydantic.Field(
        default_factory=dict,
        title="Disks",
        description="The disks connected to the domain.",
    )
    interfaces: dict[str, DomainInterface] = pydantic.Field(
        default_factory=dict,
        title="Interfaces",
        description="The interfaces connected to the domain.",
    )


class Recipe(_Model):
    URI: ClassVar[str] = "qemu:///system"

    networks: dict[str, Network] = pydantic.Field(
        default_factory=dict, title="Networks"
    )
    domains: dict[str, Domain] = pydantic.Field(default_factory=dict, title="Domains")
    disks: dict[str, Disk] = pydantic.Field(default_factory=dict, title="Disks")
    interfaces: dict[str, Interface] = pydantic.Field(
        default_factory=dict, title="Interfaces"
    )

    def provides(self) -> set[str]:
        return {*self.networks, *self.interfaces, *self.domains}

    @contextmanager
    def build(self, host: Host) -> Generator[Mapping[str, Serializable]]:
        network_names = {name: random_name() for name in self.networks}
        macs = {name: interface.mac() for name, interface in self.interfaces.items()}

        with ExitStack() as stack:
            networks: dict[str, NetworkEntity] = {}
            ips: dict[str, IPv4Address] = {}
            for name in self.networks:
                subnet = stack.enter_context(self._subnet(name, host))
                gateway, *hosts = subnet.hosts()
                ips |= self._ips(name, hosts)
                networks[name] = stack.enter_context(
                    self._network(
                        name,
                        network_names[name],
                        IPv4Interface(f"{gateway}/{subnet.prefixlen}"),
                        ips,
                        macs,
                        host,
                    )
                )

            interfaces = {
                name: BasicInterface(_mac=macs[name], _ip=str(ips[name]))
                for name in self.interfaces
            }

            directory = stack.enter_context(host.temporary_path("disks"))
            host.check(shlex.join(["mkdir", directory]))
            clones = {
                name: stack.enter_context(self._linked_clone(name, directory, host))
                for name in self.disks
            }

            domains = {
                name: stack.enter_context(
                    self._domain(name, clones, network_names, macs, host)
                )
                for name in self.domains
            }

            yield {**networks, **interfaces, **domains}

    @contextmanager
    def _subnet(self, name: str, host: Host) -> Generator[IPv4Network]:
        subnet = self.networks[name].subnet

        if subnet is not None:
            yield subnet
            return

        with SubnetReservation.new(host=host) as reservation:
            yield reservation.subnet

    def _ips(
        self, network: str, hosts: Sequence[IPv4Address]
    ) -> dict[str, IPv4Address]:
        interfaces = {
            name: interface
            for name, interface in self.interfaces.items()
            if interface.network == network
        }
        taken = [interface.ip for interface in interfaces.values()]
        free = [ip for ip in hosts if ip not in taken]

        ips: dict[str, IPv4Address] = {}
        for name, interface in interfaces.items():
            ip = interface.ip
            if ip is None:
                ip = free.pop(0)
            ips[name] = ip

        return ips

    def _network(
        self,
        name: str,
        libvirt_name: str,
        gateway: IPv4Interface,
        ips: Mapping[str, IPv4Address],
        macs: Mapping[str, str],
        host: Host,
    ) -> NetworkEntity:
        model = NetworkModel(libvirt_name).bridge(libvirt_name).ip(gateway)
        if self.networks[name].nat:
            model.nat()

        for interface_name, interface in self.interfaces.items():
            if interface.network == name:
                model.host(macs[interface_name], ips[interface_name])

        return NetworkEntity(uri=Recipe.URI, host=host, xml=model.build())

    def _linked_clone(self, name: str, directory: str, host: Host) -> LinkedClone:
        return LinkedClone(
            str(image_dir() / self.disks[name].image),
            f"{directory}/{name}.qcow2",
            host=host,
        )

    def _domain(
        self,
        name: str,
        clones: Mapping[str, LinkedClone],
        network_names: Mapping[str, str],
        macs: Mapping[str, str],
        host: Host,
    ) -> DomainEntity:
        domain = self.domains[name]

        model = (
            DomainModel(domain.arch, domain.machine)
            .memory(domain.memory)
            .cpu(domain.cpus)
            .acpi()
            .serial()
        )
        if domain.efi:
            model.efi()

        for disk_name, disk in domain.disks.items():
            model.disk(clones[disk_name].path, disk.bus)

        for interface_name, domain_interface in domain.interfaces.items():
            interface = self.interfaces[interface_name]
            model.interface(
                macs[interface_name],
                network_names[interface.network],
                domain_interface.model,
            )

        return DomainEntity(uri=Recipe.URI, host=host, xml=model.build())


class RecipeProvider(BaseRecipeProvider[Recipe]):
    @classmethod
    @override
    def model(cls) -> type[Recipe]:
        return Recipe

    @override
    def provides(self) -> set[str]:
        return self.section.provides()

    @override
    def requires(self) -> set[str]:
        return set()

    @override
    def build(
        self, objects: Mapping[str, Serializable], host: Host
    ) -> AbstractContextManager[Mapping[str, Serializable]]:
        return self.section.build(host)
