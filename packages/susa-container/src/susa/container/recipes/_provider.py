from collections.abc import Generator, Mapping
from contextlib import ExitStack, contextmanager

from typing_extensions import override

from susa.container.container import Container
from susa.container.recipes import Recipe
from susa.core.host import Host
from susa.core.serializable import Serializable
from susa.recipes import RecipeProvider as BaseRecipeProvider


class RecipeProvider(BaseRecipeProvider[Recipe]):
    @classmethod
    @override
    def model(cls) -> type[Recipe]:
        return Recipe

    @override
    def provides(self) -> set[str]:
        return set(self.section.root)

    @override
    def requires(self) -> set[str]:
        return set()

    @override
    @contextmanager
    def build(
        self, objects: Mapping[str, Serializable], host: Host
    ) -> Generator[Mapping[str, Serializable]]:
        with ExitStack() as stack:
            yield {
                name: stack.enter_context(
                    Container(
                        image=container.image,
                        privileged=container.privileged,
                        host=host,
                    )
                ).inside
                for name, container in self.section.root.items()
            }
