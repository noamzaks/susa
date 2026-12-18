from abc import ABC, abstractmethod
from collections.abc import Mapping
from contextlib import AbstractContextManager
from typing import Generic, TypeVar

import pydantic

from susa.core.host import Host
from susa.core.serializable import Serializable

Section = TypeVar("Section", bound=pydantic.BaseModel)


class RecipeProvider(ABC, Generic[Section]):
    def __init__(self, section: Section) -> None:
        self.section = section

    @classmethod
    @abstractmethod
    def model(cls) -> type[Section]: ...

    @abstractmethod
    def provides(self) -> set[str]: ...

    @abstractmethod
    def requires(self) -> set[str]: ...

    @abstractmethod
    def build(
        self, objects: Mapping[str, Serializable], host: Host
    ) -> AbstractContextManager[Mapping[str, Serializable]]: ...
