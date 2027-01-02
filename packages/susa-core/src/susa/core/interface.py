from abc import ABC, abstractmethod
from dataclasses import dataclass

from typing_extensions import override

from susa.core.serializable import SerializableDataclass


class Interface(ABC):
    @property
    @abstractmethod
    def mac(self) -> str | None: ...

    @property
    @abstractmethod
    def ip(self) -> str | None: ...

    @property
    @abstractmethod
    def name(self) -> str | None: ...


@dataclass(frozen=True)
class BasicInterface(Interface, SerializableDataclass):
    _mac: str | None = None
    _ip: str | None = None
    _name: str | None = None

    @property
    @override
    def mac(self) -> str | None:
        return self._mac

    @property
    @override
    def ip(self) -> str | None:
        return self._ip

    @property
    @override
    def name(self) -> str | None:
        return self._name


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
