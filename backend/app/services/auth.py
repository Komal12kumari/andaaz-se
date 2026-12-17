"""Who is making a request. This is the anonymous provider; accounts are in services/cognito.py."""

import hashlib
import hmac
import uuid
from typing import Protocol

from app.core.errors import Unauthorized
from app.models.recipe import Recipe
from app.repositories.base import RecipeRepository


class AuthProvider(Protocol):
    def authenticate(self, token: str) -> str:
        """Returns the owner id for a bearer token, or raises Unauthorized."""
        ...

    def create_session(self) -> str:
        """A token for a new anonymous session, or raises Forbidden if this server requires an account."""
        ...


class LocalAuthProvider:
    """Anonymous, per-browser identities signed with a server-side secret. For local use only."""

    def __init__(self, secret: bytes, recipes: RecipeRepository, samples: list[Recipe]):
        self.secret = secret
        self.recipes = recipes
        self.samples = samples

    def _sign(self, owner_id: str) -> str:
        return hmac.new(self.secret, f"session\n{owner_id}".encode(), hashlib.sha256).hexdigest()

    def create_session(self) -> str:
        owner_id = uuid.uuid4().hex
        self.recipes.create_owner(owner_id, self.samples)
        return f"{owner_id}.{self._sign(owner_id)}"

    def authenticate(self, token: str) -> str:
        owner_id, _, signature = token.partition(".")
        valid = hmac.compare_digest(self._sign(owner_id).encode(), signature.encode())
        if not valid or not self.recipes.owner_exists(owner_id):
            raise Unauthorized("Your session is no longer valid.")
        return owner_id
