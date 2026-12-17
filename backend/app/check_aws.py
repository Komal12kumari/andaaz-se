"""Checks that the AWS setup in .env works, one capability at a time.

    python -m app.check_aws           S3 and Transcribe permissions, plus DynamoDB, video storage and
                                      Cognito if those backends are selected. No model calls.
    python -m app.check_aws --model   Also makes two tiny Bedrock calls (a fraction of a rupee).

Nothing here touches family videos or recipes.
"""

import sys
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path

import boto3
import cv2
import numpy as np
from botocore.exceptions import BotoCoreError, ClientError

from app.ai.agents import StrandsRecipeModel
from app.ai.errors import AiError, describe_aws_error
from app.ai.transcribe import PREFIX, AmazonTranscriber
from app.core.config import AppMode, Settings
from app.media.alignment import Utterance
from app.services import cognito
from app.services.container import ConfigurationError, build_ai_services

Check = tuple[str, Callable[[], None], str]


def _check(label: str, action: Callable[[], None], service: str) -> bool:
    try:
        action()
    except AiError as exc:
        print(f"  FAIL  {label}\n        {exc.message}  [{exc.code}]")
    except (ClientError, BotoCoreError) as exc:
        error = describe_aws_error(exc, service)
        # This is the operator's own terminal, so the raw AWS message is useful and fine to show.
        print(f"  FAIL  {label}\n        {error.message}\n        AWS said: {exc}")
    else:
        print(f"  ok    {label}")
        return True
    return False


def hosted_checks(settings: Settings, session: boto3.Session) -> list[Check]:
    """Checks for the backends a hosted server uses. Empty for a laptop with local storage and no accounts."""
    checks: list[Check] = []
    marker = uuid.uuid4().hex

    if settings.database_backend == "dynamodb":
        def database() -> None:
            if not settings.dynamodb_table:
                raise AiError("not_configured", "DYNAMODB_TABLE is not set.")
            table = session.resource("dynamodb").Table(settings.dynamodb_table)
            key = {"pk": f"CHECK#{marker}", "sk": "CHECK"}
            table.put_item(Item=key)
            try:
                if "Item" not in table.get_item(Key=key, ConsistentRead=True):
                    raise AiError("aws_error", "DynamoDB did not return the item that was just written.")
            finally:
                table.delete_item(Key=key)

        checks.append(("DynamoDB: write, read and delete a row", database, "Amazon DynamoDB"))

    if settings.storage_backend == "s3":
        s3 = session.client("s3")
        bucket = settings.s3_media_bucket

        def round_trip(key: str) -> None:
            s3.put_object(Bucket=bucket, Key=key, Body=b"ok")
            try:
                if s3.get_object(Bucket=bucket, Key=key)["Body"].read() != b"ok":
                    raise AiError("aws_error", "S3 returned different content from what was written.")
            finally:
                s3.delete_object(Bucket=bucket, Key=key)

        def missing() -> None:
            try:
                s3.head_object(Bucket=bucket, Key=f"uploads/never-written-{marker}")
            except ClientError as exc:
                if exc.response["Error"]["Code"] in ("404", "NoSuchKey", "NotFound"):
                    return
                raise
            raise AiError("aws_error", "S3 reported an object that was never written.")

        checks += [
            ("S3: store and delete a video", lambda: round_trip(f"uploads/check-{marker}"), "Amazon S3"),
            ("S3: store and delete extracted frames", lambda: round_trip(f"work/check-{marker}"), "Amazon S3"),
            ("S3: tell a missing video apart from a forbidden one (needs s3:ListBucket)", missing, "Amazon S3"),
            ("S3: list extracted frames", lambda: s3.list_objects_v2(Bucket=bucket, Prefix=f"work/check-{marker}/"), "Amazon S3"),
        ]

    if settings.auth_backend == "cognito":
        def sign_in_service() -> None:
            if not settings.cognito_user_pool_id or not settings.cognito_client_id:
                raise AiError("not_configured", "COGNITO_USER_POOL_ID and COGNITO_CLIENT_ID must both be set.")
            try:
                cognito.client(session).initiate_auth(
                    ClientId=settings.cognito_client_id, AuthFlow="USER_PASSWORD_AUTH",
                    AuthParameters={"USERNAME": f"check-{marker}@example.invalid", "PASSWORD": marker},
                )
            except ClientError as exc:
                # "No such person" is the right answer. It proves the client exists and allows password sign-in.
                if exc.response["Error"]["Code"] in ("NotAuthorizedException", "UserNotFoundException"):
                    return
                raise

        checks.append(("Cognito: the app client exists and accepts password sign-in", sign_in_service, "Amazon Cognito"))

    return checks


def run(settings: Settings, with_model: bool) -> bool:
    session = boto3.Session(profile_name=settings.aws_profile, region_name=settings.aws_region)
    s3, transcribe = session.client("s3"), session.client("transcribe")
    bucket = settings.s3_media_bucket
    key = f"{PREFIX}/check-{uuid.uuid4().hex}.txt"

    def read_back() -> None:
        if s3.get_object(Bucket=bucket, Key=key)["Body"].read() != b"ok":
            raise AiError("aws_error", "S3 returned different content from what was written.")

    checks: list[Check] = [
        ("S3: write to the staging bucket", lambda: s3.put_object(Bucket=bucket, Key=key, Body=b"ok"), "Amazon S3"),
        ("S3: read it back", read_back, "Amazon S3"),
        ("S3: delete it", lambda: s3.delete_object(Bucket=bucket, Key=key), "Amazon S3"),
        ("Transcribe: query a job", lambda: AmazonTranscriber(s3, transcribe, bucket, [])._status("virasat-permission-check"), "Amazon Transcribe"),
    ]
    checks += hosted_checks(settings, session)
    if with_model:
        model = StrandsRecipeModel(session, settings.bedrock_model_id, settings.bedrock_max_tokens)
        utterance = Utterance(id="u001", text="add two spoons of ghee", start_s=0, end_s=2,
                              window_start_s=0, window_end_s=3, anchors=[], frame_times=[1])

        def vision() -> None:
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "check.jpg"
                ok, jpeg = cv2.imencode(".jpg", np.full((64, 64, 3), (40, 90, 200), np.uint8))
                path.write_bytes(jpeg.tobytes())
                model.observe([utterance], lambda _: [path])

        checks += [
            (f"Bedrock: {settings.bedrock_model_id} reads an image and returns structured output", vision, "Amazon Bedrock"),
            (f"Bedrock: {settings.bedrock_model_id} returns a recipe draft", lambda: model.draft([utterance], []), "Amazon Bedrock"),
        ]

    print(f"Region {settings.aws_region}, bucket {bucket}, profile {settings.aws_profile or '(default)'}\n")
    results = [_check(label, action, service) for label, action, service in checks]
    if not with_model:
        print("\nBedrock was not called. Run again with --model to check it (two small paid requests).")
    return all(results)


def main() -> int:
    settings = Settings()
    if settings.app_mode is not AppMode.AWS:
        print("APP_MODE is not aws. Set it in .env first. See docs/AWS_SETUP.md.")
        return 2
    try:
        build_ai_services(settings)
    except ConfigurationError as exc:
        print(exc)
        return 2
    return 0 if run(settings, with_model="--model" in sys.argv[1:]) else 1


if __name__ == "__main__":
    sys.exit(main())
