from ipaddress import IPv4Address, IPv4Interface
from xml.etree import ElementTree as ET

from typing_extensions import Self


class NetworkModel:
    def __init__(self, name: str) -> None:
        self.element = ET.Element("network")
        ET.SubElement(self.element, "name").text = name

    def bridge(self, name: str) -> Self:
        ET.SubElement(self.element, "bridge", name=name)

        return self

    def nat(self) -> Self:
        ET.SubElement(self.element, "forward", mode="nat")

        return self

    def domain(self, name: str) -> Self:
        ET.SubElement(self.element, "domain", name=name)

        return self

    def mtu(self, size: int) -> Self:
        ET.SubElement(self.element, "mtu", size=str(size))

        return self

    def ip(self, gateway: IPv4Interface) -> Self:
        ET.SubElement(
            self.element,
            "ip",
            address=str(gateway.ip),
            prefix=str(gateway.network.prefixlen),
        )

        return self

    def dhcp(self) -> Self:
        ip = self.element.find("ip")
        assert ip is not None
        ET.SubElement(ip, "dhcp")

        return self

    def host(self, mac: str, ip: IPv4Address, name: str | None) -> Self:
        dhcp = self.element.find("ip/dhcp")
        assert dhcp is not None
        host = ET.SubElement(dhcp, "host", mac=mac, ip=str(ip))
        if name is not None:
            host.set("name", name)

        return self

    def build(self) -> str:
        ET.indent(self.element)
        return ET.tostring(self.element, encoding="unicode")
