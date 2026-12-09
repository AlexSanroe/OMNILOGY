"""Object-storage adapter tests against a real S3-compatible in-process server."""
from __future__ import annotations

import boto3
import pytest
from moto import mock_aws
from sqlalchemy import select

from core.storage import (
    copy_file_to_repository,
    delete_stored_file,
    local_copy,
    read_file_bytes,
    resolve_stored_path,
    save_file,
)
from core.storage_backends import R2StorageBackend, storage_health
from core.validation import ValidationError
from database.models import ResearchDocument
from services.document_service import read_document, upload_document
from support import make_repository, make_user


@pytest.fixture
def r2_backend(monkeypatch):
    with mock_aws():
        client = boto3.client("s3", region_name="us-east-1")
        client.create_bucket(Bucket="omnology-private")
        backend = R2StorageBackend(bucket="omnology-private", prefix="uploads", client=client)
        monkeypatch.setattr("core.storage_backends._backend", backend)
        yield backend, client


def test_r2_round_trip_uses_private_keys_and_local_copy(r2_backend):
    _backend, client = r2_backend
    stored = save_file(b"field notes from the archive\n", filename="Notes.txt",
                       mime_type="text/plain", repository_uuid="r2-test")
    assert stored.absolute_path is None
    assert stored.relative_path.startswith("r2-test/")
    assert read_file_bytes(stored.relative_path) == b"field notes from the archive\n"

    with pytest.raises(RuntimeError):
        resolve_stored_path(stored.relative_path)
    with local_copy(stored.relative_path) as path:
        assert path.read_bytes() == b"field notes from the archive\n"
        temp_path = path
    assert not temp_path.exists()

    target, name, size, digest = copy_file_to_repository(stored.relative_path, "r2-copy")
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
    assert r2_backend[0].exists(stored.relative_path) is False


def test_r2_storage_health_probe(r2_backend):
    ok, note = storage_health()
    assert ok is True
    assert note == "r2"


def test_document_upload_and_download_through_r2(session, r2_backend):
    user = make_user(session, "r2_researcher")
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


def test_r2_rejects_path_traversal_and_oversized_reads(r2_backend):
    backend, _client = r2_backend
    with pytest.raises(ValidationError):
        backend.put_bytes("../escape.txt", b"no")
    stored = save_file(b"x" * 32, filename="small.txt", repository_uuid="r2-limits")
    with pytest.raises(ValidationError):
        read_file_bytes(stored.relative_path, max_bytes=16)
