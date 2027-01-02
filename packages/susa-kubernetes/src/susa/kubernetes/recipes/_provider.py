import uuid
from collections.abc import Generator, Mapping
from contextlib import ExitStack, contextmanager

from typing_extensions import override

from susa.core.host import Host
from susa.core.serializable import Serializable
from susa.kubernetes.network import NetworkAttachmentDefinition
from susa.kubernetes.pod import Pod
from susa.kubernetes.recipes import Recipe
from susa.kubernetes.recipes._network_manifest import network_manifest
from susa.kubernetes.recipes._pod_manifest import pod_manifest
from susa.recipes import RecipeProvider as BaseRecipeProvider


class RecipeProvider(BaseRecipeProvider[Recipe]):
    @classmethod
    @override
    def model(cls) -> type[Recipe]:
        return Recipe

    @override
    def provides(self) -> set[str]:
        return set(self.section.names())

    @override
    def requires(self) -> set[str]:
        return set()

    @override
    @contextmanager
    def build(
        self, objects: Mapping[str, Serializable], host: Host
    ) -> Generator[Mapping[str, Serializable]]:
        network_names = {name: f"susa-{uuid.uuid4()}" for name in self.section.networks}

        with ExitStack() as stack:
            networks = {
                name: stack.enter_context(
                    self._network(name, network_names[name], host)
                )
                for name in self.section.networks
            }
            pods = {
                name: stack.enter_context(self._pod(name, network_names, host))
                for name in self.section.pods
            }

            interfaces = {
                interface_name: pods[name].interface(interface_name)
                for name, pod in self.section.pods.items()
                for interface_name in pod.interfaces
            }

            yield {**networks, **pods, **interfaces}

    def _network(
        self, name: str, kubernetes_name: str, host: Host
    ) -> NetworkAttachmentDefinition:
        config = self.section.networks[name].config
        return NetworkAttachmentDefinition(
            manifest=network_manifest(kubernetes_name, self.section.namespace, config),
            context=self.section.context,
            host=host,
        )

    def _pod(self, name: str, network_names: Mapping[str, str], host: Host) -> Pod:
        pod = self.section.pods[name]
        interfaces = {
            interface_name: network_names[interface.network]
            for interface_name, interface in pod.interfaces.items()
        }
        manifest = pod_manifest(
            f"susa-{uuid.uuid4()}",
            self.section.namespace,
            pod.image,
            pod.resources,
            pod.node.selector,
            interfaces,
        )
        return Pod(manifest=manifest, context=self.section.context, host=host)
