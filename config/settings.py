"""Central application settings.

No secret is hard-coded. Values may be overridden with environment variables, a
local ``.env`` file, or Streamlit Community Cloud secrets (flat uppercase keys).
Local development defaults to SQLite and managed local files; production uses
PostgreSQL and private S3-compatible object storage.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _load_streamlit_secrets() -> None:
    """Bridge Streamlit Cloud secrets into environment variables.

    Settings are dataclass fields evaluated at import time, so secrets must be
    copied before app settings are constructed. Only flat, uppercase keys are
    imported; nested sections are intentionally ignored to avoid ambiguity.
    """
    try:
        import streamlit as st

        for key, value in st.secrets.items():
            if isinstance(key, str) and key.isupper() and os.getenv(key) is None:
                os.environ[key] = str(value)
    except Exception:
        # Local scripts/tests do not run inside a Streamlit runtime.
        pass


load_dotenv(BASE_DIR / ".env")
_load_streamlit_secrets()


@dataclass(frozen=True)
class Settings:
    app_name: str = "OMNILOGY"
    environment: str = os.getenv("OMNILOGY_ENV", "local").strip().lower()
    data_dir: Path = Path(os.getenv("OMNILOGY_DATA_DIR", str(BASE_DIR / "data")))
    database_url: str = ""
    database_ssl: str = os.getenv("OMNILOGY_DATABASE_SSL", "").strip()
    db_pool_size: int = _as_int("OMNILOGY_DB_POOL_SIZE", 5)
    db_max_overflow: int = _as_int("OMNILOGY_DB_MAX_OVERFLOW", 5)
    db_pool_recycle: int = _as_int("OMNILOGY_DB_POOL_RECYCLE", 280)
    session_timeout_minutes: int = _as_int("OMNILOGY_SESSION_TIMEOUT_MINUTES", 480)
    max_upload_mb: int = _as_int("OMNILOGY_MAX_UPLOAD_MB", 50)
    max_files_per_upload: int = _as_int("OMNILOGY_MAX_FILES_PER_UPLOAD", 8)
    max_storage_per_user_mb: int = _as_int("OMNILOGY_MAX_STORAGE_PER_USER_MB", 2048)
    page_size: int = _as_int("OMNILOGY_PAGE_SIZE", 12)
    low_memory_mode: bool = _as_bool(os.getenv("OMNILOGY_LOW_MEMORY"), True)
    allow_self_registration: bool = _as_bool(os.getenv("OMNILOGY_ALLOW_SELF_REGISTRATION"), True)
    require_email_verification: bool = _as_bool(
        os.getenv("OMNILOGY_REQUIRE_EMAIL_VERIFICATION"),
        default=False,
    )
    secret_key: str = os.getenv("OMNILOGY_SECRET_KEY", "")
    public_base_url: str = os.getenv("OMNILOGY_PUBLIC_BASE_URL", "").strip().rstrip("/")
    setup_token: str = os.getenv("OMNILOGY_SETUP_TOKEN", "")
    backup_retention: int = _as_int("OMNILOGY_BACKUP_RETENTION", 5)
    max_export_mb: int = _as_int("OMNILOGY_MAX_EXPORT_MB", 512)
    storage_quota_mb: int = _as_int("OMNILOGY_STORAGE_QUOTA_MB", 800)
    storage_warning_percent: int = _as_int("OMNILOGY_STORAGE_WARNING_PERCENT", 80)

    # Email delivery (SMTP). Zero-budget providers such as Brevo work here.
    email_transport: str = os.getenv("OMNILOGY_EMAIL_TRANSPORT", "console").strip().lower()
    smtp_host: str = os.getenv("OMNILOGY_SMTP_HOST", "").strip()
    smtp_port: int = _as_int("OMNILOGY_SMTP_PORT", 587)
    smtp_username: str = os.getenv("OMNILOGY_SMTP_USERNAME", "").strip()
    smtp_password: str = os.getenv("OMNILOGY_SMTP_PASSWORD", "")
    smtp_sender: str = os.getenv("OMNILOGY_SMTP_SENDER", "").strip()
    smtp_sender_name: str = os.getenv("OMNILOGY_SMTP_SENDER_NAME", "OMNILOGY").strip()
    smtp_starttls: bool = _as_bool(os.getenv("OMNILOGY_SMTP_STARTTLS"), default=True)

    # Authentication token and abuse-prevention limits.
    verification_token_hours: int = _as_int("OMNILOGY_VERIFICATION_TOKEN_HOURS", 24)
    reset_token_minutes: int = _as_int("OMNILOGY_RESET_TOKEN_MINUTES", 60)
    login_max_attempts: int = _as_int("OMNILOGY_LOGIN_MAX_ATTEMPTS", 5)
    login_window_minutes: int = _as_int("OMNILOGY_LOGIN_WINDOW_MINUTES", 15)
    login_lockout_minutes: int = _as_int("OMNILOGY_LOGIN_LOCKOUT_MINUTES", 15)
    registration_max_per_hour: int = _as_int("OMNILOGY_REGISTRATION_MAX_PER_HOUR", 5)

    # Object storage. Local is the development default; "s3" is the production
    # private Supabase Storage S3-compatible backend.
    storage_backend: str = os.getenv("OMNILOGY_STORAGE_BACKEND", "local").strip().lower()
    storage_prefix: str = os.getenv("OMNILOGY_STORAGE_PREFIX", "uploads").strip("/")
    s3_endpoint_url: str = os.getenv("OMNILOGY_S3_ENDPOINT_URL", "").strip().rstrip("/")
    s3_region: str = os.getenv("OMNILOGY_S3_REGION", "").strip()
    s3_access_key_id: str = os.getenv("OMNILOGY_S3_ACCESS_KEY_ID", "").strip()
    s3_secret_access_key: str = os.getenv("OMNILOGY_S3_SECRET_ACCESS_KEY", "")
    s3_upload_bucket: str = os.getenv("OMNILOGY_S3_UPLOAD_BUCKET", "").strip()
    backup_s3_bucket: str = os.getenv("OMNILOGY_BACKUP_S3_BUCKET", "").strip()

    upload_dir: Path = field(init=False)
    processed_dir: Path = field(init=False)
    backup_dir: Path = field(init=False)
    demo_dir: Path = field(init=False)
    tmp_dir: Path = field(init=False)
    db_path: Path = field(init=False)
    is_production: bool = field(init=False)
    is_postgres: bool = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "upload_dir", self.data_dir / "uploads")
        object.__setattr__(self, "processed_dir", self.data_dir / "processed")
        object.__setattr__(self, "backup_dir", self.data_dir / "backups")
        object.__setattr__(self, "demo_dir", self.data_dir / "demo")
        object.__setattr__(self, "tmp_dir", self.data_dir / "tmp")
        default_db = self.data_dir / "database" / "omnology.db"
        object.__setattr__(self, "db_path", default_db)

        if not self.database_url:
            database_url = os.getenv("OMNILOGY_DATABASE_URL") or os.getenv("DATABASE_URL") or ""
        else:
            database_url = self.database_url
        if database_url:
            # SQLAlchemy selects psycopg 3 for PostgreSQL URLs. Normalize the
            # common provider-provided ``postgresql://`` form explicitly.
            if database_url.startswith("postgres://"):
                database_url = "postgresql://" + database_url[len("postgres://"):]
            if database_url.startswith("postgresql://"):
                database_url = "postgresql+psycopg://" + database_url[len("postgresql://"):]
            object.__setattr__(self, "database_url", database_url)
        else:
            object.__setattr__(self, "database_url", f"sqlite:///{default_db.as_posix()}")

        object.__setattr__(self, "is_production", self.environment == "production")
        object.__setattr__(self, "is_postgres", self.database_url.startswith("postgresql"))
        if self.is_production and self.require_email_verification is False:
            # Production must opt explicitly out if a launch cannot send email.
            object.__setattr__(self, "require_email_verification",
                               _as_bool(os.getenv("OMNILOGY_REQUIRE_EMAIL_VERIFICATION"), True))
        if not self.database_ssl:
            object.__setattr__(self, "database_ssl", "require" if self.is_production else "prefer")

        for directory in (self.data_dir, self.upload_dir, self.processed_dir,
                          self.backup_dir, self.demo_dir, self.tmp_dir, default_db.parent):
            directory.mkdir(parents=True, exist_ok=True)

    def production_issues(self) -> list[str]:
        """Return configuration problems that block a safe production launch."""
        issues: list[str] = []
        if not self.is_postgres:
            issues.append("OMNILOGY_DATABASE_URL must point to PostgreSQL in production.")
        if self.storage_backend != "s3":
            issues.append(
                "OMNILOGY_STORAGE_BACKEND must be 's3' in production "
                "(private Supabase Storage over its S3-compatible API)."
            )
        else:
            if not all((
                self.s3_endpoint_url,
                self.s3_region,
                self.s3_access_key_id,
                self.s3_secret_access_key,
                self.s3_upload_bucket,
            )):
                issues.append(
                    "Supabase S3 endpoint, region, access key, secret and uploads bucket are incomplete."
                )
            if self.s3_endpoint_url and not self.s3_endpoint_url.startswith("https://"):
                issues.append("OMNILOGY_S3_ENDPOINT_URL must use HTTPS.")
            if (
                self.s3_access_key_id.startswith("eyJ")
                or self.s3_secret_access_key.startswith("eyJ")
            ):
                issues.append(
                    "Use Supabase Storage S3 access keys, not service-role or anon JWT keys."
                )
        if not self.backup_s3_bucket:
            issues.append("OMNILOGY_BACKUP_S3_BUCKET is required for off-platform backups.")
        elif self.backup_s3_bucket == self.s3_upload_bucket:
            issues.append("OMNILOGY_BACKUP_S3_BUCKET must be a separate private bucket.")
        if self.storage_quota_mb <= 0:
            issues.append("OMNILOGY_STORAGE_QUOTA_MB must be a positive number of megabytes.")
        if not 0 < self.storage_warning_percent < 100:
            issues.append("OMNILOGY_STORAGE_WARNING_PERCENT must be between 1 and 99.")
        if not self.public_base_url.startswith("https://"):
            issues.append("OMNILOGY_PUBLIC_BASE_URL must be the public HTTPS app URL.")
        if self.is_postgres and (
            self.database_ssl in {"allow", "prefer", "disable"}
            or any(f"sslmode={mode}" in self.database_url.lower()
                   for mode in ("allow", "prefer", "disable"))
        ):
            issues.append("PostgreSQL TLS must be required in production (sslmode=require or stronger).")
        if self.require_email_verification:
            if self.email_transport != "smtp":
                issues.append("Email verification requires OMNILOGY_EMAIL_TRANSPORT=smtp.")
            if not (self.smtp_host and self.smtp_sender):
                issues.append("SMTP host and sender are required for email verification.")
            if not self.smtp_starttls:
                issues.append("OMNILOGY_SMTP_STARTTLS must be enabled in production.")
        if len(self.secret_key) < 32:
            issues.append("OMNILOGY_SECRET_KEY must contain at least 32 random characters.")
        return issues


settings = Settings()

# File upload limit consumed by both UI and backend validation.
MAX_UPLOAD_BYTES = settings.max_upload_mb * 1024 * 1024
