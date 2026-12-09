"""Central application settings.

No secret is hard-coded. Values may be overridden with environment variables or
a local ``.env`` file. This keeps local operation simple without embedding keys.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent


def _as_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


load_dotenv(BASE_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    app_name: str = "OMNILOGY"
    environment: str = os.getenv("OMNILOGY_ENV", "local")
    data_dir: Path = Path(os.getenv("OMNILOGY_DATA_DIR", str(BASE_DIR / "data")))
    database_url: str = ""
    session_timeout_minutes: int = int(os.getenv("OMNILOGY_SESSION_TIMEOUT_MINUTES", "480"))
    max_upload_mb: int = int(os.getenv("OMNILOGY_MAX_UPLOAD_MB", "50"))
    max_files_per_upload: int = int(os.getenv("OMNILOGY_MAX_FILES_PER_UPLOAD", "8"))
    page_size: int = int(os.getenv("OMNILOGY_PAGE_SIZE", "12"))
    low_memory_mode: bool = _as_bool(os.getenv("OMNILOGY_LOW_MEMORY"), True)
    allow_self_registration: bool = _as_bool(os.getenv("OMNILOGY_ALLOW_SELF_REGISTRATION"), True)
    require_email_verification: bool = False  # no mail service in local-first v1
    secret_key: str = os.getenv("OMNILOGY_SECRET_KEY", "")
    backup_retention: int = int(os.getenv("OMNILOGY_BACKUP_RETENTION", "5"))
    upload_dir: Path = field(init=False)
    processed_dir: Path = field(init=False)
    backup_dir: Path = field(init=False)
    demo_dir: Path = field(init=False)
    db_path: Path = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "upload_dir", self.data_dir / "uploads")
        object.__setattr__(self, "processed_dir", self.data_dir / "processed")
        object.__setattr__(self, "backup_dir", self.data_dir / "backups")
        object.__setattr__(self, "demo_dir", self.data_dir / "demo")
        default_db = self.data_dir / "database" / "omnology.db"
        object.__setattr__(self, "db_path", default_db)
        if not self.database_url:
            object.__setattr__(self, "database_url", f"sqlite:///{default_db.as_posix()}")
        for directory in (self.data_dir, self.upload_dir, self.processed_dir,
                          self.backup_dir, self.demo_dir, default_db.parent):
            directory.mkdir(parents=True, exist_ok=True)


settings = Settings()

# File upload limit consumed by both UI and backend validation.
MAX_UPLOAD_BYTES = settings.max_upload_mb * 1024 * 1024
