"""Expected failures. Each maps to one HTTP status and a stable, machine-readable code."""


class AppError(Exception):
    status = 400
    code = "bad_request"

    def __init__(self, message: str, *, code: str | None = None):
        super().__init__(message)
        self.message = message
        if code:
            self.code = code


class Unauthorized(AppError):
    status, code = 401, "unauthorized"


class Forbidden(AppError):
    status, code = 403, "forbidden"


class NotFound(AppError):
    status, code = 404, "not_found"


class Conflict(AppError):
    status, code = 409, "conflict"


class TooLarge(AppError):
    status, code = 413, "file_too_large"


class UnsupportedMedia(AppError):
    status, code = 415, "unsupported_media"


class Invalid(AppError):
    status, code = 422, "validation_error"


class TooManyRequests(AppError):
    status, code = 429, "too_many_requests"


class Upstream(AppError):
    status, code = 502, "upstream_error"


class NotAvailable(AppError):
    status, code = 501, "not_available"
