from abc import ABC, abstractmethod
from typing import IO


class SerialAccessible(ABC):
    @abstractmethod
    def serial(self) -> IO[bytes]: ...
