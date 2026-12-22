import json
from contextlib import ExitStack
from pathlib import Path

import pydantic
import pytest

from susa.core import HOST, Interface
from susa.recipes import Recipe
from susa.ssh import SSH

TESTS_PATH = Path(__file__).parent
SCHEMA_PATH = TESTS_PATH.parent / "packages/susa-recipes/recipe.schema.json"


def test_schema() -> None:
    assert json.loads(SCHEMA_PATH.read_text()) == Recipe.model().model_json_schema()


def test_disk_without_image_or_size(tmp_path: Path) -> None:
    path = tmp_path / "recipe.toml"
    path.write_text("[libvirt.disks.data]")
    with pytest.raises(pydantic.ValidationError, match="needs a size"):
        Recipe.read(path)


@pytest.mark.usefixtures("host")
def test_options(tmp_path: Path) -> None:
    host = HOST.get()
    recipe = tmp_path / "recipe.toml"

    with ExitStack() as stack:
        cd = stack.enter_context(host.temporary_path("cd.iso"))
        host.upload_bytes(b"cd".ljust(2048), cd)
        recipe.write_text(
            f"""{(TESTS_PATH / "options.toml").read_text()}
[libvirt.disks.cd]
image = "{cd}"
format = "raw"
"""
        )
        objects = stack.enter_context(Recipe.read(recipe).build())
        r = objects["r"]
        assert isinstance(r, SSH)
        mi = objects["mi"]
        assert isinstance(mi, Interface)

        assert r.check("blockdev --getsize64 /dev/vda /dev/vdb").split() == [
            str(2**30).encode(),
            str(20 * 2**30).encode(),
        ]
        assert r.check("cat /dev/sr0") == b"cd".ljust(2048)

        assert r.check("getent hosts machine.susa.test").decode().split() == [
            mi.ip,
            "machine.susa.test",
        ]
        assert b"mtu 9000" in r.check("ip link")

        flags = r.check("grep -m 1 ^flags /proc/cpuinfo").split()
        assert b"avx" in flags
        assert b"avx2" not in flags

        rng = "/sys/class/misc/hw_random/rng_available"
        assert b"virtio_rng" in r.check(f"cat {rng}")
        assert r.check("cat /sys/class/tpm/tpm0/tpm_version_major") == b"2\n"
