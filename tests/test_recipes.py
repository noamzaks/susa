import json
from pathlib import Path

import pydantic
import pytest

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
def test_options() -> None:
    with Recipe.read(TESTS_PATH / "options.toml").build() as objects:
        r = objects["r"]
        assert isinstance(r, SSH)

        assert r.check("blockdev --getsize64 /dev/vda /dev/vdb").split() == [
            str(20 * 2**30).encode(),
            str(2**30).encode(),
        ]
