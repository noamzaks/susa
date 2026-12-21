import dataclasses
import json
import pkgutil
from abc import ABC, abstractmethod
from typing import ClassVar, TypeAlias, cast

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


class SerializableDataclass(Serializable):
    _IGNORED_FIELDS: ClassVar[frozenset[str]] = frozenset()

    @override
    def __getstate__(self) -> JSONLike:
        assert dataclasses.is_dataclass(self)
        return {
            field.name: SerializableDataclass._dump_value(getattr(self, field.name))
            for field in dataclasses.fields(self)
            if field.name not in self._IGNORED_FIELDS
        }

    @override
    def __setstate__(self, state: JSONLike) -> None:
        assert isinstance(state, dict)
        for name, value in state.items():
            object.__setattr__(self, name, SerializableDataclass._load_value(value))

    @staticmethod
    def _dump_value(value: object) -> JSONLike:
        match value:
            case Serializable():
                return value.dump()
            case tuple():
                elements = list(cast(tuple[object, ...], value))
                return {"tuple": SerializableDataclass._dump_value(elements)}
            case list():
                items = cast(list[object], value)
                return [SerializableDataclass._dump_value(item) for item in items]
            case dict():
                entries = cast(dict[object, object], value)
                return {"dict": SerializableDataclass._dump_entries(entries)}
            case None | bool() | int() | float() | str():
                return value
            case _:
                raise TypeError(f"Cannot serialize {value!r}")

    @staticmethod
    def _dump_entries(entries: dict[object, object]) -> dict[str, JSONLike]:
        state: dict[str, JSONLike] = {}
        for key, value in entries.items():
            if not isinstance(key, str):
                raise TypeError(f"Cannot serialize non-string key {key!r}")

            state[key] = SerializableDataclass._dump_value(value)

        return state

    @staticmethod
    def _load_value(value: JSONLike) -> object:
        match value:
            case {"tuple": list(items)}:
                return tuple(SerializableDataclass._load_value(item) for item in items)
            case {"dict": dict(entries)}:
                return {
                    key: SerializableDataclass._load_value(item)
                    for key, item in entries.items()
                }
            case dict():
                return Serializable.load(value)
            case list():
                return [SerializableDataclass._load_value(item) for item in value]
            case _:
                return value
