from pathlib import Path

import pytest

from susa.recipes import Recipe
from susa.ssh import SSHHost


@pytest.mark.usefixtures("host")
def test_sanity(session: Path) -> None:
    with Recipe.read(session).build() as objects:
        r = objects["r"]
        assert isinstance(r, SSHHost)
        assert r.check("echo sanity") == b"sanity\n"
