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


class Recipe(_Model):
    context: str = pydantic.Field(
        title="Context", description="The kubectl context of the cluster."
    )
    namespace: str = pydantic.Field(
        title="Namespace", description="The namespace to create the objects in."
    )
    pods: dict[str, Pod] = pydantic.Field(default_factory=dict, title="Pods")
