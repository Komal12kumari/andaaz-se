"""Runs the backend in APP_MODE=aws against tests/fake_aws.py, for the browser tests.

    python -m tests.e2e_aws_server <port> <web origin>             AI processing on
    python -m tests.e2e_aws_server <port> <web origin> accounts    demo mode, with Cognito sign-in

The first form also writes the sample video those tests upload, to .data-e2e-aws/cooking.mp4.
"""

import os
import shutil
import sys
from pathlib import Path

import uvicorn

from app.core.config import AppMode, Settings
from app.main import create_app
from tests.fake_aws import FakeAws
from tests.media_factory import colours


def main(port: int, origin: str, accounts: bool) -> None:
    data = Path(__file__).resolve().parents[1] / (".data-e2e-accounts" if accounts else ".data-e2e-aws")
    shutil.rmtree(data, ignore_errors=True)
    data.mkdir()
    if not accounts:
        colours(data / "cooking.mp4", [("red", 4), ("blue", 5)])

    for key in ("AWS_PROFILE", "AWS_SESSION_TOKEN", "AWS_BEARER_TOKEN_BEDROCK"):
        os.environ.pop(key, None)
    fake = FakeAws().start()
    os.environ.update(fake.env())

    settings = Settings(
        _env_file=None, app_mode=AppMode.DEMO if accounts else AppMode.AWS, data_dir=data,
        auth_backend="cognito" if accounts else "local", cognito_user_pool_id="ap-south-1_fake",
        cognito_client_id="fakeclient", cognito_allow_sign_up=accounts, cors_origins=[origin],
        public_api_url=f"http://localhost:{port}", aws_region="ap-south-1", s3_media_bucket="test-bucket",
        bedrock_model_id="test.model-v1", transcribe_poll_seconds=0.05,
    )
    uvicorn.run(create_app(settings), port=port)


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2], sys.argv[3:] == ["accounts"])
