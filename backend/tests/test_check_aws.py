"""The hosted part of `python -m app.check_aws`: it has to pass on a working setup and fail on a broken one."""

import boto3
import pytest
from moto import mock_aws

from app.check_aws import _check, hosted_checks
from app.core.config import Settings
from tests.fake_aws import FakeAws
from tests.test_repositories import create_table

REGION = "ap-south-1"


@pytest.fixture
def session(monkeypatch):
    fake = FakeAws().start()
    for key in ("AWS_PROFILE", "AWS_ENDPOINT_URL", "AWS_SESSION_TOKEN"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test")
    monkeypatch.setenv("AWS_ENDPOINT_URL_COGNITO_IDENTITY_PROVIDER", fake.url)
    try:
        with mock_aws():
            session = boto3.Session(region_name=REGION)
            create_table(session, "good-table")
            session.client("s3").create_bucket(Bucket="good-bucket", CreateBucketConfiguration={"LocationConstraint": REGION})
            yield session
    finally:
        fake.stop()


def outcomes(session, **overrides) -> dict[str, bool]:
    values = dict(
        database_backend="dynamodb", storage_backend="s3", auth_backend="cognito", aws_region=REGION,
        dynamodb_table="good-table", s3_media_bucket="good-bucket",
        cognito_user_pool_id="ap-south-1_x", cognito_client_id="client",
    )
    settings = Settings(_env_file=None, **(values | overrides))
    return {label: _check(label, action, service) for label, action, service in hosted_checks(settings, session)}


def test_a_working_setup_passes_everything(session):
    results = outcomes(session)
    assert len(results) == 6
    assert all(results.values()), results


def test_it_cleans_up_after_itself(session):
    outcomes(session)
    assert session.resource("dynamodb").Table("good-table").scan()["Items"] == []
    assert "Contents" not in session.client("s3").list_objects_v2(Bucket="good-bucket")


def test_a_wrong_table_name_fails_only_the_database_check(session, capsys):
    results = outcomes(session, dynamodb_table="typo")
    assert [label for label, ok in results.items() if not ok] == ["DynamoDB: write, read and delete a row"]
    assert "FAIL" in capsys.readouterr().out


def test_a_wrong_bucket_name_fails(session):
    results = outcomes(session, s3_media_bucket="typo-bucket")
    assert not results["S3: store and delete a video"]
    assert not results["S3: store and delete extracted frames"]


@pytest.mark.parametrize("missing", ["dynamodb_table", "cognito_client_id"])
def test_an_unset_value_fails(session, missing):
    assert not all(outcomes(session, **{missing: None}).values())


def test_a_laptop_setup_has_nothing_extra_to_check(session):
    assert outcomes(session, database_backend="sqlite", storage_backend="local", auth_backend="local") == {}
