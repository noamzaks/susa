import shlex
from collections.abc import Generator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from ipaddress import IPv4Address, IPv4Interface, IPv4Network
from typing import ClassVar

from typing_extensions import override

from susa.core.host import Host
from susa.core.interface import BasicInterface, Interface
from susa.core.paths import image_dir
from susa.core.serializable import Serializable
from susa.core.subnet import SubnetReservation
from susa.libvirt.domain import Domain
from susa.libvirt.linked_clone import LinkedClone
from susa.libvirt.network import Network
from susa.libvirt.recipes import DomainAddress, Recipe
from susa.libvirt.recipes._domain_model import DomainModel
from susa.libvirt.recipes._network_model import NetworkModel
from susa.libvirt.recipes._utilities import have_kvm, is_x86, random_name
from susa.recipes import RecipeProvider as BaseRecipeProvider


class RecipeProvider(BaseRecipeProvider[Recipe]):
    URI: ClassVar[str] = "qemu:///system"

    @classmethod
    @override
    def model(cls) -> type[Recipe]:
        return Recipe

    @override
    def provides(self) -> set[str]:
        return {
            *self.section.networks,
            *self.section.interfaces,
            *self.section.disks,
            *self.section.domains,
        }

    @override
    def requires(self) -> set[str]:
        return {
            network.uplink
            for network in self.section.networks.values()
            if network.uplink is not None
        }

    @override
    @contextmanager
    def build(
        self, objects: Mapping[str, Serializable], host: Host
    ) -> Generator[Mapping[str, Serializable]]:
        network_names = {name: random_name() for name in self.section.networks}
        macs = {
            name: interface.mac() for name, interface in self.section.interfaces.items()
        }

        with ExitStack() as stack:
            networks: dict[str, Network] = {}
            ips: dict[str, IPv4Address] = {}
            for name in self.section.networks:
                subnet = stack.enter_context(self._subnet(name, host))
                hosts = list(subnet.hosts())
                ip = self.section.networks[name].ip or hosts[0]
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

                uplink = self.section.networks[name].uplink
                if uplink is not None:
                    interface = objects[uplink]
                    assert isinstance(interface, Interface)
                    networks[name].connect(interface)

            interfaces = {
                name: BasicInterface(_mac=macs[name], _ip=str(ips[name]))
                for name in self.section.interfaces
            }

            directory = stack.enter_context(host.temporary_path("disks"))
            host.check(shlex.join(["mkdir", directory]))
            clones = {
                name: stack.enter_context(self._linked_clone(name, directory, host))
                for name in self.section.disks
            }

            domains = {
                name: stack.enter_context(
                    self._domain(name, clones, network_names, macs, host)
                )
                for name in self.section.domains
            }

            yield {**networks, **interfaces, **clones, **domains}

    @contextmanager
    def _subnet(self, name: str, host: Host) -> Generator[IPv4Network]:
        subnet = self.section.networks[name].subnet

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
            for name, interface in self.section.interfaces.items()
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
    ) -> Network:
        model = NetworkModel(libvirt_name).bridge(libvirt_name).ip(gateway)
        if self.section.networks[name].nat:
            model.nat()

        domain = self.section.networks[name].domain
        if domain is not None:
            model.domain(domain)

        mtu = self.section.networks[name].mtu
        if mtu is not None:
            model.mtu(mtu)

        if self.section.networks[name].dhcp:
            model.dhcp()
            for interface_name, interface in self.section.interfaces.items():
                if interface.network == name:
                    model.host(
                        macs[interface_name], ips[interface_name], interface.hostname
                    )

        return Network(uri=RecipeProvider.URI, host=host, xml=model.build())

    def _linked_clone(self, name: str, directory: str, host: Host) -> LinkedClone:
        disk = self.section.disks[name]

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
    ) -> Domain:
        domain = self.section.domains[name]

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
            interface = self.section.interfaces[interface_name]
            model.interface(
                macs[interface_name],
                network_names[interface.network],
                domain_interface.model,
                address(domain_interface.address),
            )

        return Domain(uri=RecipeProvider.URI, host=host, xml=model.build())


def address(model: DomainAddress | None) -> dict[str, str] | None:
    if model is None:
        return None

    attributes = model.model_dump(exclude_none=True)
    return {name: str(value) for name, value in attributes.items()}
