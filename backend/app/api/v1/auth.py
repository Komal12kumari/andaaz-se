"""Sign-in and account endpoints. They do something only when AUTH_BACKEND=cognito."""

from typing import Annotated

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, StringConstraints

from app.api.deps import Owner, Services
from app.core.errors import NotAvailable
from app.core.responses import ApiResponse, ok
from app.models.api import SessionOut
from app.services.cognito import CognitoAuth

router = APIRouter(prefix="/auth", tags=["auth"])

Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+$")]
Password = Annotated[str, Field(min_length=1, max_length=256)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32)]


class SignInIn(BaseModel):
    email: Email
    password: Password


class SignUpIn(SignInIn):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class ConfirmIn(BaseModel):
    email: Email
    code: Code


class ForgotIn(BaseModel):
    email: Email


class ResetIn(ConfirmIn):
    password: Password


def _accounts(request: Request, services: Services, email: str) -> CognitoAuth:
    auth = services.auth
    if not isinstance(auth, CognitoAuth):
        raise NotAvailable("This server doesn’t use accounts. Your cookbook is saved for this browser.", code="accounts_unavailable")
    address = request.client.host if request.client else "unknown"
    services.auth_by_address.check(address)
    # Per address as well as email, so a stranger can't lock someone out by failing on purpose.
    services.auth_by_email.check(f"{email}\n{address}")
    return auth


@router.post("/sign-in", response_model=ApiResponse[SessionOut])
def sign_in(body: SignInIn, request: Request, services: Services):
    return ok(SessionOut(token=_accounts(request, services, body.email).sign_in(body.email, body.password)))


@router.post("/sign-up", response_model=ApiResponse[None])
def sign_up(body: SignUpIn, request: Request, services: Services):
    _accounts(request, services, body.email).sign_up(body.email, body.password, body.name)
    return ok(None)


@router.post("/confirm", response_model=ApiResponse[None])
def confirm(body: ConfirmIn, request: Request, services: Services):
    _accounts(request, services, body.email).confirm(body.email, body.code)
    return ok(None)


@router.post("/forgot", response_model=ApiResponse[None])
def forgot(body: ForgotIn, request: Request, services: Services):
    _accounts(request, services, body.email).forgot(body.email)
    return ok(None)


@router.post("/reset", response_model=ApiResponse[None])
def reset(body: ResetIn, request: Request, services: Services):
    _accounts(request, services, body.email).reset(body.email, body.code, body.password)
    return ok(None)


@router.post("/sign-out", response_model=ApiResponse[None])
def sign_out(owner: Owner, services: Services):
    """Ends every session this person has, on every device."""
    if isinstance(services.auth, CognitoAuth):
        services.auth.sign_out(owner)
    return ok(None)
