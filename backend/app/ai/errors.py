"""Errors from cloud calls, turned into messages a person can act on. There is no fallback path."""

from botocore.exceptions import (
    ClientError,
    ConnectionError as BotoConnectionError,
    CredentialRetrievalError,
    NoCredentialsError,
    PartialCredentialsError,
    ProfileNotFound,
    ReadTimeoutError,
    TokenRetrievalError,
)


class AiError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(code)
        self.code = code
        self.message = message


class Interrupted(Exception):
    """The server is shutting down. The job is left as it is and resumed on the next start."""


def describe_aws_error(exc: BaseException, service: str) -> AiError:
    """The message never includes the raw AWS error text, which can contain account ids and ARNs."""
    if isinstance(exc, (NoCredentialsError, PartialCredentialsError, ProfileNotFound,
                        CredentialRetrievalError, TokenRetrievalError)):
        return AiError("aws_credentials", "The server has no usable AWS credentials. Check AWS_PROFILE or the IAM role.")
    if isinstance(exc, (BotoConnectionError, ReadTimeoutError)):
        return AiError("aws_unreachable", f"Couldn’t reach {service}. Check the connection and retry.")
    if isinstance(exc, ClientError):
        code = exc.response.get("Error", {}).get("Code", "")
        if code in {"ExpiredToken", "ExpiredTokenException", "UnrecognizedClientException",
                    "InvalidClientTokenId", "InvalidAccessKeyId", "SignatureDoesNotMatch"}:
            return AiError("aws_credentials", "AWS rejected the server’s credentials. They may have expired.")
        if code in {"AccessDenied", "AccessDeniedException"}:
            return AiError("aws_access_denied", f"AWS denied access to {service}. Check the IAM policy and, for Bedrock, model access.")
        if code in {"ThrottlingException", "TooManyRequestsException", "LimitExceededException", "SlowDown"}:
            return AiError("aws_throttled", f"{service} is rate limiting this account. Wait a minute and retry.")
        if code in {"NoSuchBucket"}:
            return AiError("aws_bucket", "The S3 bucket in S3_MEDIA_BUCKET doesn’t exist.")
        if code in {"ResourceNotFoundException", "ValidationException"}:
            return AiError("aws_request", f"{service} rejected the request. Check the region and BEDROCK_MODEL_ID.")
    return AiError("aws_error", f"{service} returned an unexpected error. You can retry.")
