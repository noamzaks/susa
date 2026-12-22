import json
from pathlib import Path

from susa.recipes import Recipe

SCHEMA_PATH = Path(__file__).parents[1] / "packages/susa-recipes/recipe.schema.json"


def test_schema() -> None:
    assert json.loads(SCHEMA_PATH.read_text()) == Recipe.model().model_json_schema()
