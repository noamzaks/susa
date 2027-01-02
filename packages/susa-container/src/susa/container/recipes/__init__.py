import pydantic

from susa.container.container import Container as ContainerEntity


class Container(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(
        title="Container", extra="forbid", validate_assignment=True
    )

    image: str = pydantic.Field(
        default=ContainerEntity.image,
        title="Image",
        description="The image of the container, the default one is built if missing.",
    )
    privileged: bool = pydantic.Field(
        default=ContainerEntity.privileged, title="Privileged"
    )


class Recipe(pydantic.RootModel[dict[str, Container]]):
    model_config = pydantic.ConfigDict(title="Container", validate_assignment=True)
