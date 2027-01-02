import importlib.metadata
import json
import tomllib
from collections.abc import Generator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from graphlib import TopologicalSorter
from pathlib import Path
from typing import Any

import pydantic
import tomli_w
from typing_extensions import override

from susa.core import HOST, Host, JSONLike, Serializable
from susa.recipes.provider import RecipeProvider


@dataclass(frozen=True)
class Recipe(Serializable):
    sections: Mapping[str, pydantic.BaseModel]

    @staticmethod
    def model() -> type[pydantic.BaseModel]:
        fields: dict[str, Any] = {
            name: (provider.model(), None)
            for name, provider in Recipe._providers().items()
        }

        return pydantic.create_model(
            "Recipe",
            __doc__="Objects to create, by the section of their provider.",
            __config__=pydantic.ConfigDict(extra="forbid", frozen=True),
            **fields,
        )

    @staticmethod
    def read(path: Path) -> "Recipe":
        match path.suffix:
            case ".toml":
                data = tomllib.loads(path.read_text())
            case ".json":
                data = json.loads(path.read_text())
            case _:
                raise ValueError(
                    f"Unknown configuration file extension {path.suffix!r}"
                )

        return Recipe(Recipe._sections(data))

    def write(self, path: Path) -> None:
        data = {
            name: section.model_dump(mode="json", exclude_defaults=True)
            for name, section in self.sections.items()
        }

        match path.suffix:
            case ".toml":
                path.write_text(tomli_w.dumps(data))
            case ".json":
                path.write_text(json.dumps(data, indent=4))
            case _:
                raise ValueError(
                    f"Unknown configuration file extension {path.suffix!r}"
                )

    def provides(self) -> set[str]:
        return {
            object_name
            for provider in self._section_providers().values()
            for object_name in provider.provides()
        }

    @contextmanager
    def build(
        self,
        host: Host | None = None,
        existing: Mapping[str, Serializable] | None = None,
    ) -> Generator[dict[str, Serializable]]:
        host = host or HOST.get()
        existing = existing or {}
        providers = self._section_providers()
        owners = {
            object_name: name
            for name, provider in providers.items()
            for object_name in provider.provides()
        }

        graph: dict[str, set[str]] = {}
        for name, provider in providers.items():
            requirements = provider.requires() - existing.keys()
            unknown = requirements - owners.keys()
            if unknown:
                raise ValueError(f"{name!r} needs unknown {', '.join(sorted(unknown))}")

            graph[name] = {owners[requirement] for requirement in requirements}

        objects: dict[str, Serializable] = {}
        with ExitStack() as stack:
            for name in TopologicalSorter(graph).static_order():
                built = providers[name].build({**existing, **objects}, host)
                objects |= stack.enter_context(built)

            yield {"_recipe": self, **objects}

    @override
    def __getstate__(self) -> JSONLike:
        return {
            name: section.model_dump(mode="json")
            for name, section in self.sections.items()
        }

    @override
    def __setstate__(self, state: JSONLike) -> None:
        object.__setattr__(self, "sections", Recipe._sections(state))

    def _section_providers(self) -> dict[str, RecipeProvider[pydantic.BaseModel]]:
        provider_classes = Recipe._providers()
        sections = Recipe._sections(self.__getstate__())
        return {
            name: provider_classes[name](section) for name, section in sections.items()
        }

    @staticmethod
    def _sections(data: JSONLike) -> dict[str, pydantic.BaseModel]:
        recipe = Recipe.model().model_validate(data)

        return {name: section for name, section in recipe if section is not None}

    @staticmethod
    def _providers() -> dict[str, type[RecipeProvider[pydantic.BaseModel]]]:
        providers: dict[str, type[RecipeProvider[pydantic.BaseModel]]] = {}
        entry_points = importlib.metadata.entry_points(group="susa.recipes.providers")
        for entry_point in sorted(
            entry_points, key=lambda entry_point: entry_point.name
        ):
            provider = entry_point.load()
            assert issubclass(provider, RecipeProvider)
            providers[entry_point.name] = provider

        return providers
