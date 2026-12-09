"""In-app notifications (no external mail service required)."""
from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from database.models import Notification, User


def notify(
    session: Session,
    user_id: int | None,
    *,
    title: str,
    message: str = "",
    link: str = "",
    kind: str = "info",
) -> None:
    if not user_id:
        return
    if session.get(User, user_id) is None:
        return
    session.add(Notification(
        user_id=user_id,
        title=title[:220],
        message=message[:2000],
        link=link[:500],
        kind=kind[:40],
    ))


def list_notifications(session: Session, user_id: int, limit: int = 12) -> list[Notification]:
    return list(session.scalars(
        select(Notification).where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc()).limit(limit)
    ).all())


def unread_count(session: Session, user_id: int) -> int:
    return int(session.scalar(
        select(func.count()).select_from(Notification).where(
            Notification.user_id == user_id, Notification.is_read.is_(False)
        )
    ) or 0)


def mark_all_read(session: Session, user_id: int) -> None:
    session.execute(update(Notification).where(
        Notification.user_id == user_id, Notification.is_read.is_(False)
    ).values(is_read=True))
