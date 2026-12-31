from collections.abc import Generator
from pathlib import Path

import pytest

from susa.container import Container
from susa.core import HOST

ROOT_PATH = Path(__file__).parents[1]
SESSIONS_PATH = ROOT_PATH / "sessions"


@pytest.fixture(
    params=sorted(SESSIONS_PATH.glob("*.susa.toml")),
    ids=lambda path: path.name.removesuffix(".susa.toml"),
)
def session(request: pytest.FixtureRequest) -> Path:
    assert isinstance(request.param, Path)
    return request.param


@pytest.fixture(params=["local", "container"])
def host(request: pytest.FixtureRequest) -> Generator[None]:
    match request.param:
        case "local":
            yield
        case "container":
            with Container() as container, HOST.set(container.inside):
                yield
        case _:
            raise KeyError(request.param)
