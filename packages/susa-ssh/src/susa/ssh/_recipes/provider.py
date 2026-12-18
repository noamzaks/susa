from collections.abc import Generator, Mapping
from contextlib import ExitStack, contextmanager

import pydantic
from typing_extensions import override

from susa.core.host import Host
from susa.core.interface import Interface
from susa.core.serializable import Serializable
from susa.recipes import RecipeProvider as BaseRecipeProvider
from susa.ssh.ssh import SSH as SSHEntity


class SSH(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(title="SSH", extra="forbid", frozen=True)

    interface: str = pydantic.Field(
        title="Interface", description="The name of the interface to connect to."
    )
    port: int | None = pydantic.Field(
        default=None, title="Port", description="The port of the SSH server."
    )
    username: str | None = pydantic.Field(
        default=None,
        title="Username",
    )
    password: str | None = pydantic.Field(
        default=None,
        title="Password",
    )


class Recipe(pydantic.RootModel[dict[str, SSH]]):
    model_config = pydantic.ConfigDict(title="SSH", frozen=True)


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
                    SSHEntity(
                        hostname=interface.ip,
                        port=ssh.port,
                        username=ssh.username,
                        password=ssh.password,
                        host=host,
                    )
                )

            yield ssh_hosts
