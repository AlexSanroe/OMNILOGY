"""Object-storage adapter tests against a real S3-compatible in-process server."""
from __future__ import annotations

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws
from sqlalchemy import select

from config.settings import settings
from core.storage import (
    copy_file_to_repository,
    delete_stored_file,
    local_copy,
    read_file_bytes,
    resolve_stored_path,
    save_file,
)
from core.storage_backends import S3StorageBackend, storage_health, storage_usage
from core.validation import ValidationError
from database.models import ResearchDocument
from services.document_service import read_document, upload_document
from support import make_repository, make_user

_BACKEND_SETTINGS = (
    "s3_endpoint_url",
    "s3_region",
    "s3_access_key_id",
    "s3_secret_access_key",
    "s3_upload_bucket",
    "backup_s3_bucket",
    "storage_quota_mb",
)


def test_unit_tests_are_isolated_from_live_object_storage():
    """A developer's .env must never point unit tests at real buckets."""
    assert settings.storage_backend == "local"
    assert settings.s3_upload_bucket == ""
    assert settings.backup_s3_bucket == ""


@pytest.fixture
def s3_backend(monkeypatch):
    """Isolated moto server with the two configured private buckets."""
    previous = {name: getattr(settings, name) for name in _BACKEND_SETTINGS}
    object.__setattr__(settings, "s3_endpoint_url", "https://s3.amazonaws.com")
    object.__setattr__(settings, "s3_region", "us-east-1")
    object.__setattr__(settings, "s3_access_key_id", "testing-access-key")
    object.__setattr__(settings, "s3_secret_access_key", "testing-secret-key")
    object.__setattr__(settings, "s3_upload_bucket", "omnology-private")
    object.__setattr__(settings, "backup_s3_bucket", "omnology-backups")
    try:
        with mock_aws():
            client = boto3.client("s3", region_name="us-east-1")
            client.create_bucket(Bucket="omnology-private")
            client.create_bucket(Bucket="omnology-backups")
            backend = S3StorageBackend(bucket="omnology-private", prefix="uploads", client=client)
            monkeypatch.setattr("core.storage_backends._backend", backend)
            yield backend, client
    finally:
        for name, value in previous.items():
            object.__setattr__(settings, name, value)


def test_s3_round_trip_uses_private_keys_and_local_copy(s3_backend):
    _backend, client = s3_backend
    stored = save_file(b"field notes from the archive\n", filename="Notes.txt",
                       mime_type="text/plain", repository_uuid="s3-test")
    assert stored.absolute_path is None
    assert stored.relative_path.startswith("s3-test/")
    assert read_file_bytes(stored.relative_path) == b"field notes from the archive\n"

    with pytest.raises(RuntimeError):
        resolve_stored_path(stored.relative_path)
    with local_copy(stored.relative_path) as path:
        assert path.read_bytes() == b"field notes from the archive\n"
        temp_path = path
    assert not temp_path.exists()

    target, name, size, digest = copy_file_to_repository(stored.relative_path, "s3-copy")
    assert read_file_bytes(target) == b"field notes from the archive\n"
    assert size == len(b"field notes from the archive\n")
    assert digest == stored.sha256
    assert name.endswith(".txt")

    key = f"uploads/{stored.relative_path}"
    head = client.head_object(Bucket="omnology-private", Key=key)
    assert head["CacheControl"] == "private, max-age=0"
    grants = client.get_object_acl(Bucket="omnology-private", Key=key)["Grants"]
    assert all("AllUsers" not in str(grant.get("Grantee", {}).get("URI", "")) for grant in grants)

    assert delete_stored_file(stored.relative_path) is True
    assert s3_backend[0].exists(stored.relative_path) is False


def test_s3_storage_health_probe(s3_backend):
    ok, note = storage_health()
    assert ok is True
    assert note == "s3"


def test_s3_client_uses_supabase_compatible_configuration(s3_backend):
    backend, _client = s3_backend
    backend._client = None
    client = backend._get_client()
    assert client.meta.config.s3["addressing_style"] == "path"
    assert client.meta.config.request_checksum_calculation == "when_required"
    assert client.meta.config.response_checksum_validation == "when_required"
    assert client.meta.config.connect_timeout == 10
    assert client.meta.config.read_timeout == 300
    assert client.meta.endpoint_url == "https://s3.amazonaws.com"


def test_document_upload_and_download_through_s3(session, s3_backend):
    user = make_user(session, "s3_researcher")
    repo = make_repository(session, user, title="Remote Object Repository")
    document = upload_document(
        session, repo, user,
        b"Excavation diary: stratum II contained charred seeds.\n",
        filename="diary.txt", mime_type="text/plain",
    )
    session.flush()
    stored_doc = session.scalar(select(ResearchDocument).where(ResearchDocument.id == document.id))
    assert stored_doc.relative_path.startswith(repo.uuid)
    assert read_document(stored_doc) == b"Excavation diary: stratum II contained charred seeds.\n"
    assert stored_doc.extraction.text.startswith("Excavation diary")


def test_s3_rejects_path_traversal_and_oversized_reads(s3_backend):
    backend, _client = s3_backend
    with pytest.raises(ValidationError):
        backend.put_bytes("../escape.txt", b"no")
    stored = save_file(b"x" * 32, filename="small.txt", repository_uuid="s3-limits")
    with pytest.raises(ValidationError):
        read_file_bytes(stored.relative_path, max_bytes=16)


def test_storage_ceiling_includes_backup_bucket_and_preserves_research(s3_backend):
    backend, client = s3_backend
    object.__setattr__(settings, "storage_quota_mb", 1)

    client.put_object(
        Bucket="omnology-backups",
        Key="omnology-backups/older-archive.zip",
        Body=b"b" * (700 * 1024),
    )
    first = save_file(b"a" * (150 * 1024), filename="first.txt", repository_uuid="quota-test")
    assert backend.exists(first.relative_path) is True

    usage = storage_usage()
    assert usage is not None
    assert usage.upload_bytes > 0
    assert usage.backup_bytes == 700 * 1024

    with pytest.raises(ValidationError, match="storage ceiling"):
        save_file(b"c" * (250 * 1024), filename="second.txt", repository_uuid="quota-test")

    # The rejected upload never wrote an object and the existing research remains.
    assert backend.exists(first.relative_path) is True
    assert read_file_bytes(first.relative_path) == b"a" * (150 * 1024)
    assert storage_usage().upload_bytes == 150 * 1024


def test_backup_upload_uses_only_the_private_backup_bucket(s3_backend, tmp_path):
    _backend, client = s3_backend
    archive = tmp_path / "omnology_backup_test.zip"
    archive.write_bytes(b"private backup archive")

    from core.production_backup import _upload_backup
    _upload_backup(archive)

    key = "omnology-backups/omnology_backup_test.zip"
    assert client.head_object(Bucket="omnology-backups", Key=key)["ContentLength"] == len(b"private backup archive")
    with pytest.raises(ClientError):
        client.head_object(Bucket="omnology-private", Key=key)
