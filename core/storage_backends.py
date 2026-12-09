"""Storage backends for managed research files.

The application always addresses files by a relative POSIX path. The local
backend stores them under ``OMNILOGY_DATA_DIR/uploads`` for development. The R2
backend stores the same keys in a private Cloudflare R2 bucket. No public URL
or public ACL is ever created: every download passes through OMNILOGY's own
permission checks.
"""
from __future__ import annotations

import contextlib
import hashlib
import posixpath
import tempfile
from pathlib import Path
from typing import Iterator

from config.settings import MAX_UPLOAD_BYTES, settings
from core.logging_config import logger
from core.validation import ValidationError, ensure_within_directory


def normalize_key(relative_path: str) -> str:
    """Validate a managed relative key and return a canonical POSIX form."""
    value = (relative_path or "").replace("\\", "/").strip()
    if not value or value.startswith("/") or (len(value) > 1 and value[1] == ":"):
        raise ValidationError("The stored file reference is invalid.")
    normalized = posixpath.normpath(value)
    if normalized in {"", ".", ".."} or normalized.startswith("../") or "/../" in f"/{normalized}/":
        raise ValidationError("The stored file reference is invalid.")
    return normalized


@contextlib.contextmanager
def _atomic_target(target: Path) -> Iterator[Path]:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(delete=False, dir=target.parent, suffix=".part")
    temp = Path(handle.name)
    handle.close()
    try:
        yield temp
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


class LocalStorageBackend:
    name = "local"

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or settings.upload_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, relative_path: str) -> Path:
        return ensure_within_directory(self.root, self.root / normalize_key(relative_path))

    def put_bytes(self, relative_path: str, data: bytes) -> None:
        target = self._path(relative_path)
        with _atomic_target(target) as temp:
            temp.write_bytes(data)

    def get_bytes(self, relative_path: str, max_bytes: int | None = None) -> bytes:
        path = self._path(relative_path)
        if not path.is_file():
            raise FileNotFoundError("The stored file is missing.")
        if max_bytes is not None and path.stat().st_size > max_bytes:
            raise ValidationError("File is too large to display.")
        return path.read_bytes()

    def size(self, relative_path: str) -> int:
        path = self._path(relative_path)
        if not path.is_file():
            raise FileNotFoundError("The stored file is missing.")
        return path.stat().st_size

    def exists(self, relative_path: str) -> bool:
        try:
            return self._path(relative_path).is_file()
        except ValidationError:
            return False

    def delete(self, relative_path: str) -> bool:
        try:
            self._path(relative_path).unlink(missing_ok=True)
            return True
        except (ValidationError, OSError):
            return False

    def local_path(self, relative_path: str) -> Path:
        path = self._path(relative_path)
        if not path.is_file():
            raise FileNotFoundError("The stored file is missing.")
        return path

    def copy(self, source_key: str, target_key: str) -> tuple[int, str]:
        source = self._path(source_key)
        if not source.is_file():
            raise FileNotFoundError("The stored file is missing.")
        digest = hashlib.sha256()
        size = 0
        with open(source, "rb") as src, _atomic_target(self._path(target_key)) as temp, open(temp, "wb") as dst:
            while chunk := src.read(1024 * 1024):
                dst.write(chunk)
                digest.update(chunk)
                size += len(chunk)
        return size, digest.hexdigest()

    def iter_objects(self) -> Iterator[str]:
        for path in self.root.rglob("*"):
            if path.is_file() and not path.name.endswith(".part"):
                yield path.relative_to(self.root).as_posix()


class R2StorageBackend:
    """Private S3-compatible Cloudflare R2 backend."""

    name = "r2"

    def __init__(self, *, bucket: str | None = None, prefix: str | None = None, client=None) -> None:
        self.bucket = bucket or settings.r2_bucket
        self.prefix = (prefix if prefix is not None else settings.storage_prefix).strip("/")
        self._client = client
        if not self.bucket:
            raise ValidationError("Object storage bucket is not configured.")

    def _get_client(self):
        if self._client is not None:
            return self._client
        import boto3
        from botocore.config import Config

        endpoint = settings.r2_endpoint
        if not endpoint and settings.r2_account_id:
            endpoint = f"https://{settings.r2_account_id}.r2.cloudflarestorage.com"
        if not endpoint:
            raise ValidationError("Object storage endpoint is not configured.")
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=settings.r2_access_key_id,
            aws_secret_access_key=settings.r2_secret_access_key,
            region_name=settings.r2_region or "auto",
            config=Config(
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "standard"},
                connect_timeout=10,
                read_timeout=60,
            ),
        )
        return self._client

    def _key(self, relative_path: str) -> str:
        key = normalize_key(relative_path)
        return f"{self.prefix}/{key}" if self.prefix else key

    def put_bytes(self, relative_path: str, data: bytes) -> None:
        self._get_client().put_object(
            Bucket=self.bucket,
            Key=self._key(relative_path),
            Body=data,
            ContentType="application/octet-stream",
            CacheControl="private, max-age=0",
            Metadata={"sha256": hashlib.sha256(data).hexdigest()},
        )

    def upload_file(self, local_path: Path, relative_path: str) -> None:
        self._get_client().upload_file(
            str(local_path),
            self.bucket,
            self._key(relative_path),
            ExtraArgs={"ContentType": "application/zip", "CacheControl": "private, max-age=0"},
        )

    def get_bytes(self, relative_path: str, max_bytes: int | None = None) -> bytes:
        from botocore.exceptions import ClientError

        try:
            response = self._get_client().get_object(Bucket=self.bucket, Key=self._key(relative_path))
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code in {"NoSuchKey", "404", "NotFound"}:
                raise FileNotFoundError("The stored file is missing.") from exc
            raise
        body = response["Body"]
        try:
            data = body.read((max_bytes or MAX_UPLOAD_BYTES * 2) + 1)
        finally:
            try:
                body.close()
            except Exception:
                pass
        if max_bytes is not None and len(data) > max_bytes:
            raise ValidationError("File is too large to display.")
        return data

    def size(self, relative_path: str) -> int:
        try:
            response = self._get_client().head_object(Bucket=self.bucket, Key=self._key(relative_path))
        except Exception as exc:
            raise FileNotFoundError("The stored file is missing.") from exc
        return int(response.get("ContentLength", 0))

    def exists(self, relative_path: str) -> bool:
        try:
            self.size(relative_path)
            return True
        except (FileNotFoundError, ValidationError, OSError):
            return False

    def delete(self, relative_path: str) -> bool:
        try:
            self._get_client().delete_object(Bucket=self.bucket, Key=self._key(relative_path))
            return True
        except Exception as exc:
            logger.warning("Could not remove stored object: %s", type(exc).__name__)
            return False

    def local_path(self, relative_path: str) -> Path:
        raise RuntimeError("Use local_copy() for object storage files.")

    @contextlib.contextmanager
    def local_copy(self, relative_path: str) -> Iterator[Path]:
        """Download one object to a private temporary file, then remove it."""
        settings.tmp_dir.mkdir(parents=True, exist_ok=True)
        handle = tempfile.NamedTemporaryFile(delete=False, dir=settings.tmp_dir, suffix=".obj")
        temp = Path(handle.name)
        handle.close()
        try:
            data = self.get_bytes(relative_path, max_bytes=MAX_UPLOAD_BYTES * 4)
            temp.write_bytes(data)
            yield temp
        finally:
            temp.unlink(missing_ok=True)

    def copy(self, source_key: str, target_key: str) -> tuple[int, str]:
        data = self.get_bytes(source_key, max_bytes=MAX_UPLOAD_BYTES * 4)
        self.put_bytes(target_key, data)
        return len(data), hashlib.sha256(data).hexdigest()

    def iter_objects(self) -> Iterator[str]:
        prefix = f"{self.prefix}/" if self.prefix else ""
        token = ""
        while True:
            kwargs = {"Bucket": self.bucket, "Prefix": prefix, "MaxKeys": 1000}
            if token:
                kwargs["ContinuationToken"] = token
            response = self._get_client().list_objects_v2(**kwargs)
            for item in response.get("Contents", []):
                key = item["Key"]
                yield key[len(prefix):] if prefix and key.startswith(prefix) else key
            if not response.get("IsTruncated"):
                break
            token = response.get("NextContinuationToken", "")
            if not token:
                break


_backend: LocalStorageBackend | R2StorageBackend | None = None


def storage_backend() -> LocalStorageBackend | R2StorageBackend:
    global _backend
    if _backend is None:
        _backend = R2StorageBackend() if settings.storage_backend == "r2" else LocalStorageBackend()
    return _backend


def reset_storage_backend() -> None:
    """Test/seam helper; production never needs to reset the backend."""
    global _backend
    _backend = None


def storage_health() -> tuple[bool, str]:
    """Perform a real private write/read/delete probe for monitoring."""
    import secrets

    backend = storage_backend()
    key = f"_health/{secrets.token_hex(8)}.txt"
    try:
        backend.put_bytes(key, b"omnology-storage-health")
        if backend.get_bytes(key, max_bytes=64) != b"omnology-storage-health":
            return False, f"{backend.name}: read mismatch"
        backend.delete(key)
        return True, backend.name
    except Exception as exc:
        logger.warning("Storage health check failed: %s", type(exc).__name__)
        return False, f"{backend.name}: {type(exc).__name__}"
