from collections.abc import Generator, Mapping
from contextlib import ExitStack, contextmanager

from typing_extensions import override

from susa.core.host import Host
from susa.core.interface import Interface
from susa.core.serializable import Serializable
from susa.recipes import RecipeProvider as BaseRecipeProvider
from susa.ssh.recipes import Recipe
from susa.ssh.ssh import SSH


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
        return {ssh.interface for ssh in self.section.root.values()}

    @override
    @contextmanager
    def build(
        self, objects: Mapping[str, Serializable], host: Host
    ) -> Generator[Mapping[str, Serializable]]:
        with ExitStack() as stack:
            ssh_hosts: dict[str, Serializable] = {}
            for name, ssh in self.section.root.items():
                interface = objects[ssh.interface]
                assert isinstance(interface, Interface)
                assert interface.ip is not None

                ssh_hosts[name] = stack.enter_context(
                    SSH(
                        hostname=interface.ip,
                        port=ssh.port,
                        username=ssh.username,
                        password=ssh.password,
                        host=host,
                    )
                )

            yield ssh_hosts
