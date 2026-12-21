from abc import ABC, abstractmethod
from dataclasses import dataclass

from typing_extensions import override

from susa.core.serializable import SerializableDataclass


class Interface(ABC):
    @property
    @abstractmethod
    def mac(self) -> str: ...

    @property
    @abstractmethod
    def ip(self) -> str | None: ...


@dataclass(frozen=True)
class BasicInterface(Interface, SerializableDataclass):
    _mac: str
    _ip: str | None

    @property
    @override
    def mac(self) -> str:
        return self._mac

    @property
    @override
    def ip(self) -> str | None:
        return self._ip


class Addressable(ABC):
    @property
    @abstractmethod
    def interfaces(self) -> list[Interface]: ...

    @property
    def ip(self) -> str:
        ips = [
            interface.ip for interface in self.interfaces if interface.ip is not None
        ]
        assert ips
        return ips[0]
