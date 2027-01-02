import pydantic


class SSH(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(
        title="SSH", extra="forbid", validate_assignment=True
    )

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
    model_config = pydantic.ConfigDict(title="SSH", validate_assignment=True)
