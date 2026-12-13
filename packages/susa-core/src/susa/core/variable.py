import contextlib
import os
from abc import ABC, abstractmethod
from collections.abc import Generator
from dataclasses import dataclass
from typing import Generic, TypeVar, cast

from typing_extensions import override

from susa.core.serializable import Serializable

T = TypeVar("T")
S = TypeVar("S", bound=Serializable)


@dataclass
class EnvironmentVariable(ABC, Generic[T]):
    name: str
    default: T | None = None

    def get(self) -> T:
        text = os.environ.get(self.name)
        if text is None:
            assert self.default is not None
            return self.default

        return self._decode(text)

    @contextlib.contextmanager
    def set(self, value: T) -> Generator[None, None, None]:
        previous = os.environ.get(self.name)
        current = self._encode(value)
        os.environ[self.name] = current

        try:
            yield
        finally:
            # Sanity.
            assert os.environ[self.name] == current

            if previous is None:
                del os.environ[self.name]
            else:
                os.environ[self.name] = previous

    @abstractmethod
    def _encode(self, value: T) -> str: ...

    @abstractmethod
    def _decode(self, text: str) -> T: ...


class TextEnvironmentVariable(EnvironmentVariable[str]):
    @override
    def _encode(self, value: str) -> str:
        return value

    @override
    def _decode(self, text: str) -> str:
        return text


class ObjectEnvironmentVariable(EnvironmentVariable[S]):
    @override
    def _encode(self, value: S) -> str:
        return value.dumps()

    @override
    def _decode(self, text: str) -> S:
        return cast(S, Serializable.loads(text))
