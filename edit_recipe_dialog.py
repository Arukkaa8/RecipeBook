"""Форма редактирования использует те же компоненты, что и добавление."""
from add_recipe_dialog import RecipeForm
class EditRecipeDialog(RecipeForm):
    def __init__(self, recipe, parent):
        super().__init__(parent,recipe)
