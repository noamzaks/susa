import random
import shlex
from collections.abc import Generator, Mapping, Sequence
from contextlib import AbstractContextManager, ExitStack, contextmanager
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
from typing import Annotated, ClassVar, Literal, Self

import pydantic
from typing_extensions import override

from susa.core.host import Host
from susa.core.interface import BasicInterface
from susa.core.paths import image_dir
from susa.core.serializable import Serializable
from susa.core.subnet import SubnetReservation
from susa.libvirt._recipes.domain_model import DomainModel
from susa.libvirt._recipes.network_model import NetworkModel
from susa.libvirt._recipes.utilities import have_kvm, is_x86, random_name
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
    ip: IPv4Address | None = pydantic.Field(
        default=None,
        title="IP",
        description="The host's IP in the subnet (defaults to its first).",
    )
    dhcp: bool = pydantic.Field(
        default=True,
        title="DHCP",
        description="Give the network's interfaces their IPs with DHCP.",
    )
    domain: str | None = pydantic.Field(
        default=None,
        title="Domain",
        description="The network's DNS domain, given to its guests by DHCP.",
    )
    mtu: pydantic.PositiveInt | None = pydantic.Field(
        default=None,
        title="MTU",
        description="The network's MTU (defaults to libvirt's choice).",
    )

    @pydantic.model_validator(mode="after")
    def _check_ip(self) -> Self:
        if self.ip is None:
            return self

        if self.subnet is None:
            raise ValueError("A network with an IP needs a subnet")

        if self.ip not in self.subnet.hosts():
            raise ValueError(f"{self.ip} isn't a host of {self.subnet}")

        return self


class Disk(_Model):
    model_config = pydantic.ConfigDict(title="Disk")

    image: str = pydantic.Field(
        title="Image",
        description="The image's path in the images directory.",
    )
    format: str = pydantic.Field(
        default="qcow2",
        title="Format",
        description="The image's format.",
    )
    new: bool = pydantic.Field(
        default=False,
        title="New",
        description="Start with an empty disk, committing it creates the image.",
    )
    size: pydantic.ByteSize | None = pydantic.Field(
        default=None,
        title="Size",
        description="The disk's size (defaults to the image's).",
    )

    @pydantic.model_validator(mode="after")
    def _check_size(self) -> Self:
        if self.new and self.size is None:
            raise ValueError("A new disk needs a size")

        return self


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
    hostname: str | None = pydantic.Field(
        default=None,
        title="Hostname",
        description="The hostname given by DHCP, which the network's DNS resolves to the interface's IP.",
    )

    def mac(self) -> str:
        octets = 6

        prefix = self.mac_prefix.split(":")
        suffix = [f"{octet:02x}" for octet in random.randbytes(octets - len(prefix))]
        return ":".join([*prefix, *suffix])


class DomainAddress(_Model):
    model_config = pydantic.ConfigDict(title="Domain Address")

    type: str = pydantic.Field(title="Type")
    domain: int | None = pydantic.Field(default=None, title="Domain")
    bus: int | None = pydantic.Field(default=None, title="Bus")
    slot: int | None = pydantic.Field(default=None, title="Slot")
    function: int | None = pydantic.Field(default=None, title="Function")


class DomainDisk(_Model):
    model_config = pydantic.ConfigDict(title="Domain Disk")

    bus: str = pydantic.Field(
        title="Bus", description="The bus through which the disk is connected."
    )
    device: Literal["disk", "cdrom"] = pydantic.Field(
        default="disk",
        title="Device",
        description="How the disk is exposed to the guest.",
    )
    address: DomainAddress | None = pydantic.Field(
        default=None,
        title="Address",
        description="The address on the bus.",
    )


class DomainInterface(_Model):
    model_config = pydantic.ConfigDict(title="Domain Interface")

    model: str = pydantic.Field(
        title="Model", description="The model of the interface."
    )
    address: DomainAddress | None = pydantic.Field(
        default=None,
        title="Address",
        description="Where the interface is on its bus (defaults to libvirt's choice).",
    )


class DomainBoot(_Model):
    model_config = pydantic.ConfigDict(title="Domain Boot")

    disk: str | None = pydantic.Field(
        default=None,
        title="Disk",
        description="The name of the disk to boot (required without a kernel).",
    )


class DomainCPU(_Model):
    model_config = pydantic.ConfigDict(title="Domain CPU")

    model: str | None = pydantic.Field(default=None, title="Model")
    features: list[str] = pydantic.Field(
        default_factory=list,
        title="Features",
        description="The CPU features to require on top of the model.",
    )


class DomainRNG(_Model):
    model_config = pydantic.ConfigDict(title="Domain RNG")

    model: str = pydantic.Field(title="Model", description="The model of the RNG.")


class DomainTPM(_Model):
    model_config = pydantic.ConfigDict(title="Domain TPM")

    model: str = pydantic.Field(title="Model", description="The model of the TPM.")
    version: str = pydantic.Field(
        default="2.0", title="Version", description="The TPM version, 1.2 or 2.0."
    )


class Domain(_Model):
    model_config = pydantic.ConfigDict(title="Domain")

    arch: str = pydantic.Field(
        title="Architecture", description="The guest's architecture."
    )
    machine: str = pydantic.Field(title="Machine", description="The machine type.")
    memory: pydantic.ByteSize = pydantic.Field(
        title="Memory", description="The guest's memory."
    )
    cpus: int = pydantic.Field(
        default=1, title="CPUs", description="The number of virtual CPUs."
    )
    cpu: DomainCPU | None = pydantic.Field(
        default=None,
        title="CPU",
        description="The virtual CPU (defaults to the hypervisor's).",
    )
    acpi: bool = pydantic.Field(
        default=False, title="ACPI", description="Expose ACPI to the guest."
    )
    efi: bool = pydantic.Field(
        default=False, title="EFI", description="Boot with EFI firmware."
    )
    secure_boot: bool | None = pydantic.Field(
        default=None,
        title="Secure Boot",
        description="Whether the EFI firmware enforces Secure Boot (defaults to libvirt's choice).",
    )
    rng: DomainRNG | None = pydantic.Field(
        default=None, title="RNG", description="The random number generator."
    )
    tpm: DomainTPM | None = pydantic.Field(
        default=None, title="TPM", description="The emulated TPM."
    )
    kernel: str | None = pydantic.Field(
        default=None,
        title="Kernel",
        description="The path of a kernel to boot in the images directory.",
    )
    initrd: str | None = pydantic.Field(
        default=None,
        title="Initrd",
        description="The path of the kernel's initrd in the images directory.",
    )
    cmdline: str | None = pydantic.Field(
        default=None,
        title="Command line",
        description="The kernel's command line.",
    )
    disks: dict[str, DomainDisk] = pydantic.Field(
        default_factory=dict,
        title="Disks",
        description="The disks connected to the domain.",
    )
    boot: DomainBoot = pydantic.Field(
        default_factory=DomainBoot,
        title="Boot",
        description="What the domain boots.",
    )
    interfaces: dict[str, DomainInterface] = pydantic.Field(
        default_factory=dict,
        title="Interfaces",
        description="The interfaces connected to the domain.",
    )

    @pydantic.model_validator(mode="after")
    def _check_boot(self) -> Self:
        if self.boot.disk is None and self.kernel is None:
            raise ValueError("A domain needs a boot disk or a kernel")

        return self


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

    @pydantic.model_validator(mode="after")
    def _check_interfaces(self) -> Self:
        for name, interface in self.interfaces.items():
            network = self.networks.get(interface.network)
            if network is None:
                raise ValueError(f"{name!r} has an unknown network")

            if network.dhcp:
                continue

            if interface.ip is None:
                raise ValueError(f"{name!r} needs an IP, its network has no DHCP")

            if interface.hostname is not None:
                raise ValueError(f"{name!r} has a hostname, its network has no DHCP")

        return self

    def provides(self) -> set[str]:
        return {*self.networks, *self.interfaces, *self.disks, *self.domains}

    @contextmanager
    def build(self, host: Host) -> Generator[Mapping[str, Serializable]]:
        network_names = {name: random_name() for name in self.networks}
        macs = {name: interface.mac() for name, interface in self.interfaces.items()}

        with ExitStack() as stack:
            networks: dict[str, NetworkEntity] = {}
            ips: dict[str, IPv4Address] = {}
            for name in self.networks:
                subnet = stack.enter_context(self._subnet(name, host))
                hosts = list(subnet.hosts())
                ip = self.networks[name].ip or hosts[0]
                hosts.remove(ip)
                ips |= self._ips(name, hosts)
                networks[name] = stack.enter_context(
                    self._network(
                        name,
                        network_names[name],
                        IPv4Interface(f"{ip}/{subnet.prefixlen}"),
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

            yield {**networks, **interfaces, **clones, **domains}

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
            elif ip not in hosts:
                raise ValueError(f"{name!r} can't have the IP {ip} in its network")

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

        domain = self.networks[name].domain
        if domain is not None:
            model.domain(domain)

        mtu = self.networks[name].mtu
        if mtu is not None:
            model.mtu(mtu)

        if self.networks[name].dhcp:
            model.dhcp()
            for interface_name, interface in self.interfaces.items():
                if interface.network == name:
                    model.host(
                        macs[interface_name], ips[interface_name], interface.hostname
                    )

        return NetworkEntity(uri=Recipe.URI, host=host, xml=model.build())

    def _linked_clone(self, name: str, directory: str, host: Host) -> LinkedClone:
        disk = self.disks[name]

        return LinkedClone(
            str(image_dir() / disk.image),
            f"{directory}/{name}.qcow2",
            backing_format=disk.format,
            host=host,
            new=disk.new,
            size=disk.size,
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
            DomainModel(
                "kvm" if have_kvm(domain.arch, host) else "qemu",
                domain.arch,
                domain.machine,
            )
            .memory(domain.memory)
            .vcpus(domain.cpus)
            .serial()
            .guest_agent()
            .silent_audio()
        )
        if domain.cpu is not None:
            model.cpu(domain.cpu.model, domain.cpu.features)

            if is_x86(domain.arch) and domain.cpu.features:
                model.check_cpu()

        if domain.acpi:
            model.acpi()

        if is_x86(domain.arch) and not domain.efi:
            model.bios_serial()

        if domain.efi:
            model.efi()

        if domain.secure_boot is not None:
            model.secure_boot(domain.secure_boot)

        if domain.rng is not None:
            model.rng(domain.rng.model)

        if domain.tpm is not None:
            model.tpm(domain.tpm.model, domain.tpm.version)

        if domain.kernel is not None:
            model.kernel(str(image_dir() / domain.kernel))

        if domain.initrd is not None:
            model.initrd(str(image_dir() / domain.initrd))

        if domain.cmdline is not None:
            model.cmdline(domain.cmdline)

        for disk_name, disk in domain.disks.items():
            model.disk(
                clones[disk_name].path,
                disk.bus,
                disk.device,
                address(disk.address),
            )

        if domain.boot.disk is not None:
            model.boot_disk(clones[domain.boot.disk].path)

        for interface_name, domain_interface in domain.interfaces.items():
            interface = self.interfaces[interface_name]
            model.interface(
                macs[interface_name],
                network_names[interface.network],
                domain_interface.model,
                address(domain_interface.address),
            )

        return DomainEntity(uri=Recipe.URI, host=host, xml=model.build())


def address(model: DomainAddress | None) -> dict[str, str] | None:
    if model is None:
        return None

    attributes = model.model_dump(exclude_none=True)
    return {name: str(value) for name, value in attributes.items()}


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
