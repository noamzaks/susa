from ipaddress import IPv4Address, IPv4Interface
from typing import Self
from xml.etree import ElementTree as ET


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

    def ip(self, gateway: IPv4Interface) -> Self:
        ip = ET.SubElement(
            self.element,
            "ip",
            address=str(gateway.ip),
            prefix=str(gateway.network.prefixlen),
        )
        ET.SubElement(ip, "dhcp")

        return self

    def host(self, mac: str, ip: IPv4Address) -> Self:
        dhcp = self.element.find("ip/dhcp")
        assert dhcp is not None
        ET.SubElement(dhcp, "host", mac=mac, ip=str(ip))

        return self

    def build(self) -> str:
        ET.indent(self.element)
        return ET.tostring(self.element, encoding="unicode")
