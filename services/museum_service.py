"""Digital museum collections and object documentation (never physical shipping)."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from config.constants import MUSEUM_OBJECT_CATEGORIES
from core.permissions import can_moderate, is_authenticated, require
from core.storage import read_file_bytes, save_file
from core.utilities import unique_slug
from core.validation import ValidationError, clean_text, safe_filename, validate_title
from database.models import MuseumAttachment, MuseumCollection, MuseumObject, Repository, User


def _can_manage_object(user: User | None, obj: MuseumObject) -> bool:
    return is_authenticated(user) and (obj.created_by == user.id or can_moderate(user))


def create_collection(
    session: Session,
    creator: User,
    *,
    name: str,
    description: str = "",
    organization_id: int | None = None,
) -> MuseumCollection:
    require(is_authenticated(creator), "Sign in to create a museum collection.")
    name = validate_title(name, "Collection name")
    if session.scalar(select(MuseumCollection.id).where(func.lower(MuseumCollection.name) == name.lower())):
        raise ValidationError("A collection with this name already exists.")
    slugs = set(session.scalars(select(MuseumCollection.slug)).all())
    collection = MuseumCollection(
        name=name,
        slug=unique_slug(name, slugs),
        description=clean_text(description, max_length=10000),
        organization_id=organization_id,
        created_by=creator.id,
    )
    session.add(collection)
    session.flush()
    return collection


def list_collections(session: Session, include_demo: bool = True) -> list[MuseumCollection]:
    stmt = select(MuseumCollection).options(
        selectinload(MuseumCollection.objects),
        selectinload(MuseumCollection.organization),
    ).order_by(MuseumCollection.name)
    if not include_demo:
        stmt = stmt.where(MuseumCollection.is_demo.is_(False))
    return list(session.scalars(stmt).all())


def get_collection(session: Session, collection_id: int) -> MuseumCollection | None:
    return session.scalar(select(MuseumCollection).options(
        selectinload(MuseumCollection.objects),
        selectinload(MuseumCollection.organization),
    ).where(MuseumCollection.id == collection_id))


def create_object(
    session: Session,
    collection: MuseumCollection,
    creator: User,
    *,
    title: str,
    description: str,
    object_category: str,
    context: str = "",
    current_repository: str = "",
    physical_location: str = "",
    creator_source: str = "",
    date_provenance: str = "",
    rights: str = "",
    related_repository_id: int | None = None,
    image_file: object | None = None,
    image_filename: str = "",
    image_mime: str = "",
    is_demo: bool = False,
) -> MuseumObject:
    require(is_authenticated(creator), "Sign in to document museum objects.")
    title = validate_title(title, "Object name")
    if object_category not in MUSEUM_OBJECT_CATEGORIES:
        raise ValidationError("Choose a valid object category.")
    if len(description.strip()) < 10:
        raise ValidationError("Add a factual description of at least 10 characters.")
    if related_repository_id:
        repo = session.get(Repository, related_repository_id)
        if repo is None or repo.is_deleted:
            raise ValidationError("The related repository could not be found.")
    obj = MuseumObject(
        collection_id=collection.id,
        title=title,
        description=clean_text(description, max_length=20000),
        object_category=object_category,
        context=clean_text(context, max_length=20000),
        current_repository=clean_text(current_repository, max_length=255, allow_newlines=False),
        physical_location=clean_text(physical_location, max_length=255, allow_newlines=False),
        creator_source=clean_text(creator_source, max_length=255, allow_newlines=False),
        date_provenance=clean_text(date_provenance, max_length=255, allow_newlines=False),
        rights=clean_text(rights, max_length=255, allow_newlines=False),
        related_repository_id=related_repository_id,
        created_by=creator.id,
        is_demo=is_demo,
    )
    session.add(obj)
    session.flush()
    if image_file is not None and image_filename:
        _attach_image(session, obj, creator, image_file, image_filename, image_mime, collection)
    session.flush()
    return obj


def _attach_image(
    session: Session,
    obj: MuseumObject,
    creator: User,
    image_file: object,
    filename: str,
    mime: str,
    collection: MuseumCollection,
) -> None:
    safe = safe_filename(filename)
    ext = safe.rsplit(".", 1)[-1].lower() if "." in safe else ""
    if ext not in {"png", "jpg", "jpeg", "gif", "webp", "tif", "tiff"}:
        raise ValidationError("Object images must be PNG, JPEG, GIF, WebP or TIFF.")
    stored = save_file(image_file, filename=safe, mime_type=mime,
                       repository_uuid=f"museum-{collection.id}")
    obj.image_relative_path = stored.relative_path
    obj.image_filename = stored.original_name
    obj.image_mime = stored.mime_type


def add_attachment(
    session: Session,
    obj: MuseumObject,
    actor: User,
    file_obj: object,
    *,
    filename: str,
    mime_type: str = "",
) -> MuseumAttachment:
    require(_can_manage_object(actor, obj), "Only the object's creator or a moderator can add media.")
    stored = save_file(file_obj, filename=filename, mime_type=mime_type,
                       repository_uuid=f"museum-{obj.collection_id}")
    attachment = MuseumAttachment(
        museum_object_id=obj.id,
        original_filename=stored.original_name,
        stored_filename=stored.stored_name,
        relative_path=stored.relative_path,
        mime_type=stored.mime_type,
        size_bytes=stored.size_bytes,
        sha256=stored.sha256,
        created_by=actor.id,
    )
    session.add(attachment)
    session.flush()
    return attachment


def update_object(session: Session, obj: MuseumObject, actor: User, changes: dict) -> MuseumObject:
    require(_can_manage_object(actor, obj), "Only the object's creator or a moderator can edit this record.")
    for field, max_len in (
        ("description", 20000), ("context", 20000), ("current_repository", 255),
        ("physical_location", 255), ("creator_source", 255), ("date_provenance", 255),
        ("rights", 255), ("title", 220),
    ):
        if field not in changes:
            continue
        if field == "title":
            obj.title = validate_title(changes[field], "Object name")
        else:
            setattr(obj, field, clean_text(changes[field], max_length=max_len,
                                           allow_newlines=field in {"description", "context"}))
    if "object_category" in changes:
        if changes["object_category"] not in MUSEUM_OBJECT_CATEGORIES:
            raise ValidationError("Invalid object category.")
        obj.object_category = changes["object_category"]
    if "related_repository_id" in changes:
        obj.related_repository_id = changes["related_repository_id"] or None
    session.flush()
    return obj


def get_object(session: Session, object_id: int) -> MuseumObject | None:
    return session.scalar(select(MuseumObject).options(
        selectinload(MuseumObject.collection),
        selectinload(MuseumObject.related_repository),
        selectinload(MuseumObject.attachments),
    ).where(MuseumObject.id == object_id))


def list_objects(
    session: Session,
    *,
    collection_id: int | None = None,
    category: str | None = None,
    search: str = "",
    limit: int = 100,
) -> list[MuseumObject]:
    stmt = select(MuseumObject).options(
        selectinload(MuseumObject.collection),
        selectinload(MuseumObject.attachments),
    )
    if collection_id:
        stmt = stmt.where(MuseumObject.collection_id == collection_id)
    if category:
        stmt = stmt.where(MuseumObject.object_category == category)
    if search:
        pattern = f"%{search.strip()[:100]}%"
        stmt = stmt.where(MuseumObject.title.ilike(pattern) | MuseumObject.description.ilike(pattern))
    return list(session.scalars(stmt.order_by(MuseumObject.created_at.desc()).limit(limit)).all())


def object_image_bytes(obj: MuseumObject) -> bytes | None:
    if not obj.image_relative_path:
        return None
    try:
        return read_file_bytes(obj.image_relative_path, max_bytes=25 * 1024 * 1024)
    except (FileNotFoundError, ValidationError):
        return None


def can_manage_object(user: User | None, obj: MuseumObject) -> bool:
    return _can_manage_object(user, obj)
