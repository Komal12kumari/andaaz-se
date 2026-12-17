from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.errors import Conflict, NotFound, Unauthorized
from app.models.api import RecipeOut
from app.services.container import Container


def get_container(request: Request) -> Container:
    return request.app.state.container


Services = Annotated[Container, Depends(get_container)]

_bearer = HTTPBearer(auto_error=False)


def get_owner(
    services: Services,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> str:
    if credentials is None:
        raise Unauthorized("Sign in or start a demo session first.")
    return services.auth.authenticate(credentials.credentials)


Owner = Annotated[str, Depends(get_owner)]


def owned_recipe(recipe_id: str, owner: Owner, services: Services) -> RecipeOut:
    """A recipe belonging to the caller, deleted or not. Other people's recipes are indistinguishable from missing ones."""
    recipe = services.recipes.get(owner, recipe_id)
    if recipe is None:
        raise NotFound("That recipe doesn’t exist.")
    return recipe


def active_recipe(recipe: Annotated[RecipeOut, Depends(owned_recipe)]) -> RecipeOut:
    if recipe.deleted_at is not None:
        raise Conflict("This recipe has been deleted. Restore it first.", code="recipe_deleted")
    return recipe


AnyRecipe = Annotated[RecipeOut, Depends(owned_recipe)]
ActiveRecipe = Annotated[RecipeOut, Depends(active_recipe)]
