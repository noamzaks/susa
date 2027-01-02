import uuid
from collections.abc import Generator, Mapping
from contextlib import ExitStack, contextmanager

from typing_extensions import override

from susa.core.host import Host
from susa.core.serializable import Serializable
from susa.kubernetes.pod import Pod
from susa.kubernetes.recipes import Recipe
from susa.kubernetes.recipes._pod_manifest import pod_manifest
from susa.recipes import RecipeProvider as BaseRecipeProvider


class RecipeProvider(BaseRecipeProvider[Recipe]):
    @classmethod
    @override
    def model(cls) -> type[Recipe]:
        return Recipe

    @override
    def provides(self) -> set[str]:
        return {*self.section.pods}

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
                name: stack.enter_context(self._pod(name, host))
                for name in self.section.pods
            }

    def _pod(self, name: str, host: Host) -> Pod:
        pod = self.section.pods[name]
        manifest = pod_manifest(
            f"susa-{uuid.uuid4()}",
            self.section.namespace,
            pod.image,
            pod.resources,
            pod.node.selector,
        )
        return Pod(manifest=manifest, context=self.section.context, host=host)
