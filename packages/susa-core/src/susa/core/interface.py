from abc import ABC, abstractmethod
from dataclasses import dataclass

from typing_extensions import override

from susa.core.serializable import JSONLike, Serializable


class Interface(ABC):
    @property
    @abstractmethod
    def mac(self) -> str: ...

    @property
    @abstractmethod
    def ip(self) -> str | None: ...


@dataclass(frozen=True)
class BasicInterface(Interface, Serializable):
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

    @override
    def __getstate__(self) -> JSONLike:
        return {"mac": self._mac, "ip": self._ip}

    @override
    def __setstate__(self, state: JSONLike) -> None:
        assert isinstance(state, dict)
        object.__setattr__(self, "_mac", state["mac"])
        object.__setattr__(self, "_ip", state["ip"])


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
