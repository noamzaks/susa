from abc import ABC, abstractmethod
from typing import IO


class Sniffable(ABC):
    @abstractmethod
    def sniffer(self) -> IO[bytes]: ...
