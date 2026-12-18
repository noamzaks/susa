import json

from susa.recipes.recipe import Recipe

print(json.dumps(Recipe.model().model_json_schema(), indent=4))
