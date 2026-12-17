import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Request, Response, status
from starlette.concurrency import run_in_threadpool

from app.ai import kitchen
from app.ai.errors import AiError

from app.api.deps import ActiveRecipe, AnyRecipe, Owner, Services
from app.core.errors import Conflict, Invalid, NotAvailable, NotFound, TooLarge, UnsupportedMedia, Upstream
from app.core.responses import ApiResponse, ok
from app.models.api import (
    ChatIn,
    ChatOut,
    ChecklistIn,
    CompareOut,
    CookingIn,
    ConfirmMeasurementIn,
    DecisionOut,
    DecisionStatus,
    FavoriteIn,
    FrameOut,
    RecipeCreate,
    RecipeOut,
    RecipePatch,
    RecipeStatus,
    VideoOut,
)
from app.models.recipe import Cook
from app.services.quota import Paid
from app.services.storage import utc_in
from app.workflows.pipeline import AlignmentResult, AndaazResult, SceneResult

router = APIRouter(prefix="/recipes", tags=["recipes"])


@router.get("", response_model=ApiResponse[list[RecipeOut]])
def list_recipes(owner: Owner, services: Services, deleted: bool = False):
    return ok(services.recipes.list(owner, deleted=deleted))


@router.post("", response_model=ApiResponse[RecipeOut], status_code=status.HTTP_201_CREATED)
def create_recipe(body: RecipeCreate, owner: Owner, services: Services, response: Response):
    upload = services.uploads.get(body.upload_id)
    if upload is None or upload.owner_id != owner:
        raise NotFound("That upload doesn’t exist.")
    if upload.sha256 is None:
        fingerprint = services.storage.finalize(upload)
        if fingerprint is None:
            raise Conflict("The video hasn’t finished uploading.", code="upload_incomplete")
        services.uploads.mark_stored(upload.id, fingerprint)

    draft = RecipeOut(
        id=uuid.uuid4().hex,
        status=RecipeStatus.DRAFT,
        title=body.title,
        is_demo=False,
        cook=Cook(name=body.cook_name, relation=body.cook_relation or body.cook_name),
        cuisine=body.cuisine,
        language=body.language,
        art="draft",
        summary="",
        family_story=body.family_story or None,
        ingredients=[],
        steps=[],
        interpretations=[],
        favorite=False,
        decisions={},
        checked=[],
        has_video=True,
        created_at=datetime.now(UTC),
        deleted_at=None,
    )
    recipe_id = services.recipes.create_draft(owner, draft, body.upload_id)
    if recipe_id != draft.id:
        response.status_code = status.HTTP_200_OK  # a repeat of a request that already succeeded
    return ok(services.recipes.get(owner, recipe_id))


@router.get("/{recipe_id}", response_model=ApiResponse[RecipeOut])
def get_recipe(recipe: AnyRecipe):
    return ok(recipe)


@router.patch("/{recipe_id}", response_model=ApiResponse[RecipeOut])
def update_recipe(body: RecipePatch, recipe: AnyRecipe, owner: Owner, services: Services):
    if recipe.deleted_at is not None and body.deleted is None:
        raise Conflict("This recipe has been deleted. Restore it first.", code="recipe_deleted")
    services.recipes.patch(owner, recipe.id, body)
    return ok(services.recipes.get(owner, recipe.id))


@router.delete("/{recipe_id}", response_model=ApiResponse[None])
def delete_recipe(recipe: AnyRecipe, owner: Owner, services: Services, permanent: bool = False):
    """Soft-deletes by default. `permanent=true` removes an already deleted recipe, its jobs and its video."""
    if not permanent:
        services.recipes.soft_delete(owner, recipe.id)
        return ok(None)
    if recipe.deleted_at is None:
        raise Conflict("Delete the recipe first. Only deleted recipes can be removed permanently.", code="not_deleted")

    # A running stage could write frames or a transcript back after we had deleted them.
    if services.jobs.is_active(owner, recipe.id):
        raise Conflict("This video is still being processed. Try again in a few minutes.", code="job_active")

    upload_id = services.recipes.upload_id_for(owner, recipe.id)
    upload = services.uploads.get(upload_id) if upload_id else None
    if upload_id:
        # Files first: if this fails, the recipe still exists and the deletion can be retried.
        services.artifacts.delete(upload_id)
        services.storage.delete(upload_id)
    services.recipes.purge(owner, recipe.id)
    if upload:
        link_expires = upload.created_at + timedelta(seconds=services.settings.presigned_url_ttl_seconds)
        if services.storage.links_outlive_deletion and link_expires > datetime.now(UTC):
            # The upload link still works and could put the video back. Keep the record, so the sweep
            # for abandoned uploads deletes anything that reappears.
            services.uploads.release(upload.id)
        else:
            services.uploads.delete(upload.id)
    return ok(None)


@router.post("/{recipe_id}/favorite", response_model=ApiResponse[RecipeOut])
def set_favorite(body: FavoriteIn, recipe: ActiveRecipe, owner: Owner, services: Services):
    services.recipes.set_favorite(owner, recipe.id, body.favorite)
    return ok(services.recipes.get(owner, recipe.id))


@router.post("/{recipe_id}/checklist", response_model=ApiResponse[RecipeOut])
def update_checklist(body: ChecklistIn, recipe: ActiveRecipe, owner: Owner, services: Services):
    if body.clear:
        services.recipes.clear_checked(owner, recipe.id)
    else:
        if body.ingredient not in {i.name for i in recipe.ingredients}:
            raise Invalid("That ingredient isn’t in this recipe.", code="unknown_ingredient")
        services.recipes.set_checked(owner, recipe.id, body.ingredient, body.checked)
    return ok(services.recipes.get(owner, recipe.id))


@router.post("/{recipe_id}/confirm-measurement", response_model=ApiResponse[RecipeOut])
def confirm_measurement(body: ConfirmMeasurementIn, recipe: ActiveRecipe, owner: Owner, services: Services):
    item = next((i for i in recipe.interpretations if i.id == body.interpretation_id), None)
    if item is None:
        raise NotFound("That instruction isn’t part of this recipe.")

    decision = None
    if body.status is DecisionStatus.CONFIRMED:
        # The server supplies the value: "confirmed" always means the estimate as stored.
        if item.estimated_quantity is None:
            raise Invalid("There is no estimate to confirm for this instruction.", code="no_estimate")
        decision = DecisionOut(status=body.status, value=item.estimated_quantity)
    elif body.status is not None:
        decision = DecisionOut(status=body.status, value=body.value)

    services.recipes.set_decision(owner, recipe.id, item.id, decision)
    return ok(services.recipes.get(owner, recipe.id))


@router.post("/{recipe_id}/chat", response_model=ApiResponse[ChatOut])
def chat(body: ChatIn, recipe: ActiveRecipe, owner: Owner, services: Services):
    if not recipe.steps:
        raise Conflict("This recipe hasn’t been generated yet, so there is nothing to ask about.", code="recipe_not_ready")
    if services.kitchen is not None:
        services.quota.spend(owner, Paid.QUESTION)
    try:
        return ok(services.assistant.answer(recipe, body.question))
    except AiError as exc:
        raise Upstream(exc.message, code=exc.code) from exc


@router.post("/{recipe_id}/cooking", response_model=ApiResponse[RecipeOut])
def save_cooking_place(body: CookingIn, recipe: ActiveRecipe, owner: Owner, services: Services):
    if body.step is not None and body.step > len(recipe.steps):
        raise Invalid("That step isn’t in this recipe.", code="unknown_step")
    services.recipes.set_cooking_step(owner, recipe.id, body.step)
    return ok(services.recipes.get(owner, recipe.id))


@router.post("/{recipe_id}/compare", response_model=ApiResponse[CompareOut])
async def compare(step: int, request: Request, recipe: ActiveRecipe, owner: Owner, services: Services):
    """Compares a JPEG of the caller's pan with a frame from this step of the family's video. The photo is not stored."""
    if services.kitchen is None:
        raise NotAvailable("Photo comparison needs AI processing, which is switched off on this server.", code="ai_unavailable")
    target = next((s for s in recipe.steps if s.order == step), None)
    if target is None:
        raise NotFound("That step isn’t in this recipe.")
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "image/jpeg":
        raise UnsupportedMedia("Send the photo as a JPEG.")

    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > kitchen.MAX_PHOTO_BYTES:
            raise TooLarge("That photo is over 5 MB.")

    def run() -> CompareOut:
        photo = kitchen.safe_jpeg(bytes(data))
        upload_id = services.recipes.upload_id_for(owner, recipe.id)
        frames = _stored_frames(services, upload_id) if upload_id else {}
        frame_id = kitchen.reference_frame_id(list(frames.items()), target)
        reference = services.artifacts.frame(upload_id, frame_id) if upload_id and frame_id else None
        if reference is None:
            raise Conflict("There’s no frame from the video for this step to compare with.", code="no_reference")
        services.quota.spend(owner, Paid.PHOTO)
        try:
            reply = services.kitchen.compare_photos(kitchen.comparison_text(recipe, target), reference, photo)
        except AiError as exc:
            raise Upstream(exc.message, code=exc.code) from exc
        return kitchen.checked_comparison(recipe, target, reply)

    return ok(await run_in_threadpool(run))


def _stored_frames(services: Services, upload_id: str) -> dict[str, float]:
    stored = {}
    for name, model in (("scenes.json", SceneResult), ("alignment.json", AlignmentResult), ("andaaz.json", AndaazResult)):
        result = services.artifacts.read(upload_id, name, model)
        for item in result.frames if result else []:
            stored[item.id] = item.t
    return stored


@router.get("/{recipe_id}/video", response_model=ApiResponse[VideoOut])
def get_video(recipe: AnyRecipe, owner: Owner, services: Services):
    upload_id = services.recipes.upload_id_for(owner, recipe.id)
    if upload_id is None:
        raise NotFound("This recipe has no video.")
    expires_at = utc_in(services.settings.playback_url_ttl_seconds)
    return ok(VideoOut(url=services.storage.playback_url(upload_id, expires_at), expires_at=expires_at))


@router.get("/{recipe_id}/frames", response_model=ApiResponse[list[FrameOut]])
def get_frames(recipe: AnyRecipe, owner: Owner, services: Services):
    """Frames extracted from this recipe's video so far, in time order. Empty until processing has found some."""
    upload_id = services.recipes.upload_id_for(owner, recipe.id)
    if upload_id is None:
        return ok([])
    stored = _stored_frames(services, upload_id)
    expires_at = utc_in(services.settings.playback_url_ttl_seconds)
    return ok([
        FrameOut(id=frame_id, t=t, url=services.storage.frame_url(upload_id, frame_id, expires_at))
        for frame_id, t in sorted(stored.items(), key=lambda kv: (kv[1], kv[0]))
    ])
