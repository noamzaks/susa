from typing import Self

import pydantic


class _Model(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid", validate_assignment=True)


class PodNode(_Model):
    model_config = pydantic.ConfigDict(title="Pod Node")

    selector: dict[str, str] = pydantic.Field(
        default_factory=dict,
        title="Selector",
        description="The labels the node must have.",
    )


class PodNetwork(_Model):
    model_config = pydantic.ConfigDict(title="Pod Network")

    config: dict[str, pydantic.JsonValue] = pydantic.Field(
        title="Config", description="The CNI configuration of the network."
    )


class PodInterface(_Model):
    model_config = pydantic.ConfigDict(title="Pod Interface")

    network: str = pydantic.Field(
        title="Network", description="The network the interface is connected to."
    )


class Pod(_Model):
    model_config = pydantic.ConfigDict(title="Pod")

    image: str = pydantic.Field(
        title="Image", description="The SUSA image, in a registry the cluster can use."
    )
    resources: dict[str, str] = pydantic.Field(
        default_factory=dict,
        title="Resources",
        description="The resources to reserve, which are also the limits.",
    )
    node: PodNode = pydantic.Field(
        default_factory=PodNode,
        title="Node",
        description="The node to run the pod on.",
    )
    interfaces: dict[str, PodInterface] = pydantic.Field(
        default_factory=dict,
        title="Interfaces",
        description="The interfaces to add to the pod with Multus.",
    )


class Recipe(_Model):
    context: str = pydantic.Field(
        title="Context", description="The kubectl context of the cluster."
    )
    namespace: str = pydantic.Field(
        title="Namespace", description="The namespace to create the objects in."
    )
    networks: dict[str, PodNetwork] = pydantic.Field(
        default_factory=dict, title="Networks"
    )
    pods: dict[str, Pod] = pydantic.Field(default_factory=dict, title="Pods")

    @pydantic.model_validator(mode="after")
    def _check_interfaces(self) -> Self:
        for pod in self.pods.values():
            for name, interface in pod.interfaces.items():
                if interface.network not in self.networks:
                    raise ValueError(f"{name!r} has an unknown network")

        names = self.names()
        for name in names:
            if names.count(name) > 1:
                raise ValueError(f"{name!r} is used more than once")

        return self

    def names(self) -> list[str]:
        interfaces = [name for pod in self.pods.values() for name in pod.interfaces]
        return [*self.networks, *self.pods, *interfaces]
