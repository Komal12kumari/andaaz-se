"""Accounts, with an Amazon Cognito user pool.

The browser sends its email and password to this API over TLS, and the API passes them to Cognito. They are
never stored or logged here. After Cognito accepts them, the API issues its own short-lived session token, so
Cognito's tokens never reach the browser and signing out takes effect immediately.

The user pool client has no secret and these calls are unsigned: they need no IAM permission at all.
"""

import hashlib
import hmac
import time
from collections.abc import Callable
from typing import Any

from botocore import UNSIGNED
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.errors import AppError, Forbidden, Invalid, TooManyRequests, Unauthorized, Upstream
from app.models.recipe import Recipe
from app.repositories.base import RecipeRepository

_WRONG = "That email and password don’t match."
_BAD_CODE = "That code is wrong or has expired."


def client(session: Any) -> Any:
    config = Config(signature_version=UNSIGNED, connect_timeout=5, read_timeout=10, retries={"max_attempts": 2, "mode": "standard"})
    return session.client("cognito-idp", config=config)


def _call(fn: Callable[..., Any], **kwargs: Any) -> Any:
    try:
        return fn(**kwargs)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        raise _translate(code) from None
    except BotoCoreError:
        raise Upstream("We couldn’t reach the sign-in service. Please try again.") from None


def _translate(code: str) -> AppError:
    match code:
        case "NotAuthorizedException" | "UserNotFoundException":
            return Forbidden(_WRONG, code="invalid_credentials")
        case "UserNotConfirmedException":
            return Forbidden("Confirm your email address first. We sent you a code.", code="unconfirmed")
        case "PasswordResetRequiredException":
            return Forbidden("This password has to be reset. Use “Forgot password?”.", code="password_reset_required")
        case "CodeMismatchException" | "ExpiredCodeException":
            return Invalid(_BAD_CODE, code="invalid_code")
        case "InvalidPasswordException":
            return Invalid("Choose a longer password, with upper and lower case letters and a number.", code="weak_password")
        case "TooManyRequestsException" | "LimitExceededException" | "TooManyFailedAttemptsException":
            return TooManyRequests("Too many attempts. Wait a few minutes and try again.")
        case _:
            return Upstream("The sign-in service returned an error. Please try again.")


class CognitoAuth:
    def __init__(
        self, idp: Any, pool_id: str, client_id: str, secret: bytes, recipes: RecipeRepository,
        samples: list[Recipe], *, ttl_seconds: int, allow_sign_up: bool,
    ):
        self.idp = idp
        self.pool_id = pool_id
        self.client_id = client_id
        self.secret = secret
        self.recipes = recipes
        self.samples = samples
        self.ttl_seconds = ttl_seconds
        self.allow_sign_up = allow_sign_up

    # --- session tokens

    def _sign(self, payload: str) -> str:
        return hmac.new(self.secret, f"account-session\n{payload}".encode(), hashlib.sha256).hexdigest()

    def _issue(self, owner_id: str, epoch: int) -> str:
        payload = f"{owner_id}.{epoch}.{int(time.time()) + self.ttl_seconds}"
        return f"{payload}.{self._sign(payload)}"

    def authenticate(self, token: str) -> str:
        payload, _, signature = token.rpartition(".")
        if not hmac.compare_digest(self._sign(payload).encode(), signature.encode()):
            raise Unauthorized("Your session is no longer valid. Sign in again.")
        owner_id, epoch, expires = payload.split(".")
        if int(expires) <= time.time() or self.recipes.session_epoch(owner_id) != int(epoch):
            raise Unauthorized("Your session has ended. Sign in again.")
        return owner_id

    def create_session(self) -> str:
        raise Forbidden("Sign in to use this cookbook.", code="sign_in_required")

    # --- accounts

    def sign_in(self, email: str, password: str) -> str:
        owner_id = self._owner_for(email, password)
        epoch = self.recipes.session_epoch(owner_id)
        if epoch is None:
            self.recipes.create_owner(owner_id, self.samples)
            epoch = self.recipes.session_epoch(owner_id) or 0
        return self._issue(owner_id, epoch)

    def _owner_for(self, email: str, password: str) -> str:
        """Checks the password with Cognito and returns the id of that person's cookbook."""
        result = _call(
            self.idp.initiate_auth, ClientId=self.client_id, AuthFlow="USER_PASSWORD_AUTH",
            AuthParameters={"USERNAME": email, "PASSWORD": password},
        )
        tokens = result.get("AuthenticationResult")
        if not tokens:
            if result.get("ChallengeName") == "NEW_PASSWORD_REQUIRED":
                raise Forbidden("This password is temporary. Use “Forgot password?” to choose your own.", code="password_reset_required")
            raise Forbidden("This account needs a sign-in step this app doesn’t support.", code="unsupported_challenge")

        user = _call(self.idp.get_user, AccessToken=tokens["AccessToken"])
        attributes = {a["Name"]: a["Value"] for a in user["UserAttributes"]}
        # The cookbook belongs to Cognito's immutable user id, not to the email address, which can change hands.
        return hashlib.sha256(f"{self.pool_id}\n{attributes['sub']}".encode()).hexdigest()[:32]

    def sign_out(self, owner_id: str) -> None:
        self.recipes.end_sessions(owner_id)

    def sign_up(self, email: str, password: str, name: str) -> None:
        if not self.allow_sign_up:
            raise Forbidden("New accounts are by invitation on this server.", code="sign_up_closed")
        try:
            self.idp.sign_up(
                ClientId=self.client_id, Username=email, Password=password,
                UserAttributes=[{"Name": "email", "Value": email}, {"Name": "name", "Value": name}],
            )
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            if code != "UsernameExistsException":  # same answer either way: don't reveal who has an account
                raise _translate(code) from None
        except BotoCoreError:
            raise Upstream("We couldn’t reach the sign-in service. Please try again.") from None

    def confirm(self, email: str, code: str) -> None:
        try:
            _call(self.idp.confirm_sign_up, ClientId=self.client_id, Username=email, ConfirmationCode=code)
        except Forbidden:
            raise Invalid(_BAD_CODE, code="invalid_code") from None

    def forgot(self, email: str) -> None:
        try:
            self.idp.forgot_password(ClientId=self.client_id, Username=email)
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "")
            # An unknown or unverified address gets the same answer as a known one.
            if code not in ("UserNotFoundException", "InvalidParameterException", "NotAuthorizedException"):
                raise _translate(code) from None
        except BotoCoreError:
            raise Upstream("We couldn’t reach the sign-in service. Please try again.") from None

    def reset(self, email: str, code: str, password: str) -> None:
        try:
            _call(self.idp.confirm_forgot_password, ClientId=self.client_id, Username=email, ConfirmationCode=code, Password=password)
        except Forbidden:
            raise Invalid(_BAD_CODE, code="invalid_code") from None
        # Someone who resets a password may have lost a device. Sign out wherever they were signed in.
        try:
            owner_id = self._owner_for(email, password)
        except AppError:
            return  # the password is changed either way
        self.recipes.end_sessions(owner_id)
