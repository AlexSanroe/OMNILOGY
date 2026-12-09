"""Small, dependency-light helpers shared across OMNILOGY."""
from __future__ import annotations

import json
import re
import unicodedata
import uuid
from datetime import datetime, timezone
from typing import Any


def utcnow() -> datetime:
    """Return naive UTC for SQLite consistency."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def new_uuid() -> str:
    return str(uuid.uuid4())


def slugify(value: str) -> str:
    normalised = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", normalised).strip("-").lower()
    return re.sub(r"-{2,}", "-", slug)[:90] or "research"


def unique_slug(base: str, existing: set[str]) -> str:
    root = slugify(base)
    if root not in existing:
        return root
    for n in range(2, 10000):
        candidate = f"{root}-{n}"
        if candidate not in existing:
            return candidate
    return f"{root}-{uuid.uuid4().hex[:8]}"


def split_tags(raw: str | None) -> list[str]:
    if not raw:
        return []
    seen: set[str] = set()
    tags: list[str] = []
    for item in re.split(r"[,;\n]+", raw):
        tag = re.sub(r"\s+", " ", item).strip().strip("#")[:60]
        key = tag.casefold()
        if tag and key not in seen:
            seen.add(key)
            tags.append(tag)
        if len(tags) >= 25:
            break
    return tags


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def json_loads(value: str | None, fallback: Any = None) -> Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return fallback


def human_size(size: int | None) -> str:
    n = float(size or 0)
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} GB"


def format_date(value: datetime | None, with_time: bool = False) -> str:
    if not value:
        return "—"
    return value.strftime("%d %b %Y, %H:%M" if with_time else "%d %b %Y")


def truncate(text: str | None, length: int = 220) -> str:
    clean = re.sub(r"\s+", " ", text or "").strip()
    return clean if len(clean) <= length else clean[: length - 1].rstrip() + "…"


def initials(name: str | None, fallback: str = "?") -> str:
    parts = [p for p in re.split(r"\s+", name or "") if p]
    if not parts:
        return fallback.upper()
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()


def owner_label_for_repository(repo: Any) -> str:
    if getattr(repo, "organization", None) is not None:
        return repo.organization.name
    profile = getattr(getattr(repo, "owner", None), "profile", None)
    return (profile.full_name if profile and profile.full_name else repo.owner.username)
