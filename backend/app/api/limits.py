"""Request body ceilings.

FastAPI reads a JSON body into memory before any dependency runs, including authentication, so the size has
to be limited before the request reaches it.
"""

import json
import re

from starlette.types import ASGIApp, Message, Receive, Scope, Send

DEFAULT_LIMIT = 1024 * 1024
_PHOTO = re.compile(r"/api/v1/recipes/[^/]+/compare")
PHOTO_LIMIT = 6 * 1024 * 1024
# A refused body up to this size is read and thrown away first. Behind a proxy, answering while the client is
# still sending leaves it waiting for a response that never arrives.
DRAIN_LIMIT = 32 * 1024 * 1024


def limit_for(path: str) -> int | None:
    if path.startswith("/api/v1/media/"):
        return None  # local video uploads: streamed to disk, and capped by the size declared at presign
    return PHOTO_LIMIT if _PHOTO.fullmatch(path) else DEFAULT_LIMIT


class _TooLarge(Exception):
    pass


class BodyLimit:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        limit = limit_for(scope["path"]) if scope["type"] == "http" else None
        if limit is None:
            return await self.app(scope, receive, send)

        headers = dict(scope["headers"])
        declared = headers.get(b"content-length")
        if declared is not None and (not declared.isdigit() or int(declared) > limit):
            if declared.isdigit() and int(declared) <= DRAIN_LIMIT:
                await self._drain(receive)
            return await self._refuse(send)

        received = 0
        exceeded = False
        started = False
        more_body = True

        async def counted() -> Message:
            nonlocal received, exceeded, more_body
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                more_body = message.get("more_body", False)
                if received > limit:
                    exceeded = True
                    raise _TooLarge
            return message

        async def guarded(message: Message) -> None:
            nonlocal started
            if exceeded:
                return  # whatever the app makes of the aborted read is replaced by the 413 below
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self.app(scope, counted, guarded)
        except Exception:
            if not exceeded:
                raise
        if exceeded and not started:
            if more_body:  # otherwise the whole body is already in, and another receive() would wait forever
                await self._drain(receive)
            await self._refuse(send)

    @staticmethod
    async def _drain(receive: Receive) -> None:
        discarded = 0
        while discarded <= DRAIN_LIMIT:
            message = await receive()
            if message["type"] != "http.request" or not message.get("more_body"):
                return
            discarded += len(message.get("body", b""))

    @staticmethod
    async def _refuse(send: Send) -> None:
        body = json.dumps({
            "success": False, "data": None, "error": {"code": "request_too_large", "message": "That request is too large."},
        }).encode()
        await send({
            "type": "http.response.start", "status": 413,
            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode()), (b"connection", b"close")],
        })
        await send({"type": "http.response.body", "body": body})
