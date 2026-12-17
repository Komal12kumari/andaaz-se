from fastapi import APIRouter, status

from app.api.deps import Owner, Services
from app.core.errors import NotFound
from app.core.responses import ApiResponse, ok
from app.models.api import CollectionCreate, CollectionOut

router = APIRouter(prefix="/collections", tags=["collections"])


@router.get("", response_model=ApiResponse[list[CollectionOut]])
def list_collections(owner: Owner, services: Services):
    return ok(services.collections.list(owner))


@router.post("", response_model=ApiResponse[CollectionOut], status_code=status.HTTP_201_CREATED)
def create_collection(body: CollectionCreate, owner: Owner, services: Services):
    return ok(services.collections.create(owner, body.name))


@router.delete("/{collection_id}", response_model=ApiResponse[None])
def delete_collection(collection_id: str, owner: Owner, services: Services):
    if services.collections.get(owner, collection_id) is None:
        raise NotFound("That collection doesn’t exist.")
    services.collections.delete(owner, collection_id)
    return ok(None)


def _set_member(owner: str, services: Services, collection_id: str, recipe_id: str, member: bool):
    if services.collections.get(owner, collection_id) is None:
        raise NotFound("That collection doesn’t exist.")
    if services.recipes.get(owner, recipe_id) is None:
        raise NotFound("That recipe doesn’t exist.")
    services.collections.set_member(owner, collection_id, recipe_id, member)
    return ok(services.collections.get(owner, collection_id))


@router.put("/{collection_id}/recipes/{recipe_id}", response_model=ApiResponse[CollectionOut])
def add_recipe(collection_id: str, recipe_id: str, owner: Owner, services: Services):
    return _set_member(owner, services, collection_id, recipe_id, True)


@router.delete("/{collection_id}/recipes/{recipe_id}", response_model=ApiResponse[CollectionOut])
def remove_recipe(collection_id: str, recipe_id: str, owner: Owner, services: Services):
    return _set_member(owner, services, collection_id, recipe_id, False)
