"""Validation and sanitisation used by both services and Streamlit forms."""
from __future__ import annotations

import re
from pathlib import Path

from config.constants import ALLOWED_EXTENSIONS, MAX_DESCRIPTION, MAX_TITLE

EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")
USERNAME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]{2,31}$")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
RESERVED_USERNAMES = {"admin", "administrator", "omnology", "root", "system", "moderator"}

PASSWORD_MIN = 12
PASSWORD_MAX = 72  # bcrypt byte ceiling


class ValidationError(ValueError):
    """Raised when untrusted input fails validation."""


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def normalize_username(username: str) -> str:
    return (username or "").strip()


def validate_email(email: str) -> str:
    value = normalize_email(email)
    if len(value) > 255 or not EMAIL_RE.match(value):
        raise ValidationError("Enter a valid email address.")
    return value


def validate_username(username: str) -> str:
    value = normalize_username(username)
    if not USERNAME_RE.match(value):
        raise ValidationError("Username must be 3–32 characters, start with a letter, and contain only letters, numbers or underscores.")
    if value.lower() in RESERVED_USERNAMES:
        # The first-run administrator may choose "admin" via the setup service.
        raise ValidationError("This username is reserved. Choose another.")
    return value


def password_errors(password: str, confirmation: str | None = None) -> list[str]:
    errors: list[str] = []
    if len(password) < PASSWORD_MIN:
        errors.append(f"Use at least {PASSWORD_MIN} characters.")
    if len(password.encode("utf-8")) > PASSWORD_MAX:
        errors.append("Password is too long (maximum 72 bytes).")
    if not re.search(r"[A-Z]", password):
        errors.append("Add an uppercase letter.")
    if not re.search(r"[a-z]", password):
        errors.append("Add a lowercase letter.")
    if not re.search(r"\d", password):
        errors.append("Add a number.")
    if not re.search(r"[^A-Za-z0-9]", password):
        errors.append("Add a symbol.")
    if confirmation is not None and password != confirmation:
        errors.append("Passwords do not match.")
    return errors


def validate_password(password: str, confirmation: str | None = None) -> None:
    errors = password_errors(password, confirmation)
    if errors:
        raise ValidationError(" ".join(errors))


def clean_text(value: str | None, *, max_length: int | None = None, allow_newlines: bool = True) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n")
    text = CONTROL_CHARS_RE.sub("", text)
    if not allow_newlines:
        text = text.replace("\n", " ")
    text = text.strip()
    if max_length is not None and len(text) > max_length:
        raise ValidationError(f"Text exceeds the maximum length of {max_length:,} characters.")
    return text


def validate_title(value: str, label: str = "Title") -> str:
    title = clean_text(value, max_length=MAX_TITLE, allow_newlines=False)
    if len(title) < 3:
        raise ValidationError(f"{label} must be at least 3 characters.")
    return title


def validate_description(value: str, required: bool = False) -> str:
    description = clean_text(value, max_length=MAX_DESCRIPTION)
    if required and len(description) < 20:
        raise ValidationError("Description must be at least 20 characters.")
    return description


def validate_http_url(value: str) -> str:
    value = clean_text(value, max_length=500, allow_newlines=False)
    if not value:
        return ""
    if not re.match(r"^https?://[^\s]+$", value, re.IGNORECASE):
        raise ValidationError("Enter a full web address beginning with http:// or https://.")
    return value


def safe_filename(filename: str) -> str:
    """Return a display-safe basename, never a path."""
    raw = (filename or "").replace("\\", "/")
    name = Path(raw).name
    name = CONTROL_CHARS_RE.sub("", name).strip().lstrip(".")
    name = re.sub(r"[^A-Za-z0-9._ ()\-]+", "_", name)
    name = re.sub(r"\s{2,}", " ", name)
    if len(name) > 180:
        stem, dot, ext = name.rpartition(".")
        name = (stem[:160] + dot + ext[:15]) if dot else name[:180]
    if not name or name in {".", ".."}:
        raise ValidationError("The uploaded file has an unsafe filename.")
    return name


def validate_extension(filename: str, reported_mime: str | None = None) -> tuple[str, str]:
    safe = safe_filename(filename)
    extension = safe.rsplit(".", 1)[-1].lower() if "." in safe else ""
    if extension not in ALLOWED_EXTENSIONS:
        supported = ", ".join(sorted(ALLOWED_EXTENSIONS))
        raise ValidationError(f"Unsupported file type '.{extension or 'none'}'. Supported formats: {supported}.")
    allowed_mimes = ALLOWED_EXTENSIONS[extension]
    mime = (reported_mime or "").lower().split(";")[0].strip()
    # Browsers frequently use generic MIME types; extension remains the primary allow-list.
    if mime and mime not in {"application/octet-stream", "binary/octet-stream"} and mime not in allowed_mimes:
        raise ValidationError(f"The file content type does not match the .{extension} extension.")
    return safe, extension


def validate_file_size(size: int, max_bytes: int) -> None:
    if size <= 0:
        raise ValidationError("The uploaded file is empty.")
    if size > max_bytes:
        raise ValidationError(f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit.")


def validate_coordinates(latitude: float | None, longitude: float | None) -> None:
    if latitude is None and longitude is None:
        return
    if latitude is None or longitude is None:
        raise ValidationError("Provide both latitude and longitude, or neither.")
    if not -90 <= float(latitude) <= 90:
        raise ValidationError("Latitude must be between -90 and 90.")
    if not -180 <= float(longitude) <= 180:
        raise ValidationError("Longitude must be between -180 and 180.")


def ensure_within_directory(base: Path, candidate: Path) -> Path:
    base_resolved = base.resolve()
    candidate_resolved = candidate.resolve()
    if candidate_resolved != base_resolved and base_resolved not in candidate_resolved.parents:
        raise ValidationError("Unsafe file path rejected.")
    return candidate_resolved
