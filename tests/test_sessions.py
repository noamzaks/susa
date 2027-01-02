import os
from pathlib import Path
from subprocess import TimeoutExpired

import pytest

from susa.recipes import Recipe
from susa.ssh import SSH


@pytest.mark.usefixtures("host")
def test_sanity(session: Path) -> None:
    with Recipe.read(session).build() as objects:
        r = objects["r"]
        assert isinstance(r, SSH)
        assert r.check("echo sanity") == b"sanity\n"
        assert b"icrnl" in r.terminal("stty -a").complete().stdout.split()
        process = r.terminal("stty size", os.terminal_size((132, 43)))
        assert process.stdout.read() == b"43 132\r\n"
        assert process.complete().returncode == 0

        r.start("sleep 1000").kill_and_complete()
        with pytest.raises(TimeoutExpired):
            r.run("sleep 1000", timeout=1)
