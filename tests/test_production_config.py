"""Production configuration guard and readiness validation."""
from __future__ import annotations

from pathlib import Path

from config.settings import Settings


def _production_settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="production",
        data_dir=tmp_path / "data",
        database_url="postgresql+psycopg://user:secret@db.example.org/omnology",
        database_ssl="require",
        require_email_verification=True,
        secret_key="x" * 48,
        public_base_url="https://omnology.example.org",
        setup_token="setup-token-value",
        email_transport="smtp",
        smtp_host="smtp-relay.brevo.com",
        smtp_sender="research@example.org",
        storage_backend="r2",
        r2_account_id="account-id",
        r2_access_key_id="access-key",
        r2_secret_access_key="secret-key",
        r2_bucket="omnology-uploads",
        backup_r2_bucket="omnology-backups",
    )


def test_complete_production_configuration_has_no_blocking_issues(tmp_path):
    assert _production_settings(tmp_path).production_issues() == []


def test_local_defaults_are_intentionally_not_production_ready(tmp_path):
    local = Settings(
        environment="local",
        data_dir=tmp_path / "data",
        database_url=f"sqlite:///{(tmp_path / 'local.db').as_posix()}",
        storage_backend="local",
        email_transport="console",
    )
    issues = local.production_issues()
    assert any("PostgreSQL" in issue for issue in issues)
    assert any("r2" in issue.lower() for issue in issues)
    assert any("HTTPS" in issue for issue in issues)
    assert any("SECRET_KEY" in issue for issue in issues)


def test_production_rejects_plaintext_database_tls_and_smtp(tmp_path):
    settings = _production_settings(tmp_path)
    object.__setattr__(
        settings, "database_url", settings.database_url + "?sslmode=disable"
    )
    object.__setattr__(settings, "smtp_starttls", False)
    issues = " ".join(settings.production_issues())
    assert "PostgreSQL TLS" in issues
    assert "SMTP_STARTTLS" in issues


def test_production_rejects_incomplete_storage_email_and_secret(tmp_path):
    settings = _production_settings(tmp_path)
    object.__setattr__(settings, "storage_backend", "local")
    object.__setattr__(settings, "email_transport", "console")
    object.__setattr__(settings, "secret_key", "short")
    object.__setattr__(settings, "public_base_url", "http://insecure.example.org")
    object.__setattr__(settings, "backup_r2_bucket", "")
    issues = " ".join(settings.production_issues())
    assert "STORAGE_BACKEND" in issues
    assert "EMAIL_TRANSPORT" in issues
    assert "SECRET_KEY" in issues
    assert "HTTPS" in issues
    assert "BACKUP_R2_BUCKET" in issues
