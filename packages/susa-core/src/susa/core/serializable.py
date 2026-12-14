import json
import pkgutil
from abc import ABC, abstractmethod
from typing import TypeAlias

from typing_extensions import override

JSONLike: TypeAlias = (
    "None | bool | int | float | str | list[JSONLike] | dict[str, JSONLike]"
)


class Serializable(ABC):
    @override
    @abstractmethod
    def __getstate__(self) -> JSONLike: ...

    @abstractmethod
    def __setstate__(self, state: JSONLike) -> None: ...

    def dump(self) -> JSONLike:
        return {
            "cls": f"{self.__class__.__module__}:{self.__class__.__qualname__}",
            "state": self.__getstate__(),
        }

    def dumps(self) -> str:
        return json.dumps(self.dump())

    @staticmethod
    def load(state: JSONLike) -> "Serializable":
        assert isinstance(state, dict)
        assert isinstance(state["cls"], str)
        cls = pkgutil.resolve_name(state["cls"])

        result = object.__new__(cls)
        assert isinstance(result, Serializable)
        result.__setstate__(state["state"])

        return result

    @staticmethod
    def loads(state: str) -> "Serializable":
        return Serializable.load(json.loads(state))


class Stateless(Serializable):
    @override
    def __getstate__(self) -> JSONLike:
        return None

    @override
    def __setstate__(self, state: JSONLike) -> None:
        assert state is None
