import random
from ipaddress import IPv4Address, IPv4Network
from typing import Annotated, Literal, Self

import pydantic


class _Model(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid", validate_assignment=True)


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
    uplink: str | None = pydantic.Field(
        default=None,
        title="Uplink",
        description="The name of an interface from the host's recipe to connect to the network.",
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
