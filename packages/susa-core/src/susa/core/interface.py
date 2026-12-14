from abc import ABC, abstractmethod
from dataclasses import dataclass

from typing_extensions import override


class Interface(ABC):
    @property
    @abstractmethod
    def mac(self) -> str: ...

    @property
    @abstractmethod
    def ip(self) -> str | None: ...


@dataclass(frozen=True)
class BasicInterface(Interface):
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
