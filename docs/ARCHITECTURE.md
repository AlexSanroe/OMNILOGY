# OMNILOGY Architecture

OMNILOGY is a Streamlit research knowledge platform. The same codebase runs in two
configurations:

| Mode | Database | Managed files | Intended use |
|------|----------|---------------|--------------|
| Local (`OMNILOGY_ENV=local`) | SQLite | `data/uploads` | Development, tests, offline research |
| Production (`OMNILOGY_ENV=production`) | PostgreSQL (Neon) | Private Supabase Storage | Multi-user public research platform |

Production startup is **fail-closed**: if PostgreSQL, Supabase Storage's S3 endpoint and credentials,
HTTPS public URL, SMTP, secret key or the separate backup bucket is missing, `app.py` displays the
configuration problems and stops before initialising the database. A deployment therefore cannot
silently run with local-only defaults.

## 1. Deployment topology

```text
                         HTTPS
  Public visitor ──────────────────────┐
  Signed-in researcher ────────────────┤
                                       ▼
                         Streamlit Community Cloud
                       ┌─────────────────────────────┐
                       │ app.py                      │
                       │  production readiness gate  │
                       │  schema migration           │
                       │  route whitelist            │
                       │  views/ + services/         │
                       └───────┬─────────────┬───────┘
                               │             │
                     TLS, pooled│             │ TLS, S3 API
                               ▼             ▼
                    Neon PostgreSQL     Supabase Storage
                    (metadata, users,   (private uploads +
                     audit, revisions)   private backups)
                               ▲
                               │ SMTP/TLS
                         Brevo transactional email
                         (verification + reset)
```

Backups can also be produced by a GitHub Actions workflow that uses the same
settings and writes to the separate private Supabase Storage backup bucket.
Streamlit Community Cloud itself is an ephemeral container; PostgreSQL and
Supabase Storage are the durable stores.

## 2. Request lifecycle

```text
Browser
  │  Streamlit websocket
  ▼
app.py
  ├─ set page config + inject central CSS/theme
  ├─ production? → validate all required configuration, else stop
  ├─ init_db() (Alembic on PostgreSQL; idempotent)
  ├─ no accounts? → views/auth.py :: render_first_run()
  ├─ ?page=verify / ?page=reset → token routes
  ├─ not signed in and not guest? → views/auth.py :: render_landing()
  ├─ resolve route from ?page=… (explicit whitelist)
  ├─ render sidebar + header
  └─ dispatch to views/<route>.py :: render(current_user)
        └─ service functions
              └─ SQLAlchemy session + storage backend
```

`app.py` catches `PermissionError` separately and shows a safe message for
unexpected exceptions. Details go to the application log; stack traces and
secrets are not shown in the UI.

Routes: `dashboard`, `repository`, `repositories`, `contribution`,
`contributions`, `explore`, `museum`, `knowledge`, `discussion`, `discussions`,
`organization`, `organizations`, `researcher`, `researchers`, `assistant`,
`analytics`, `settings`.

All routes except `settings` are publicly viewable; services still restrict
private/draft data. `settings` requires an authenticated session.

## 3. Layers

| Layer | Location | Responsibility |
|-------|----------|----------------|
| Shell | `app.py` | Production gate, startup, first-run gate, routing, error boundary |
| Presentation | `views/`, `components/` | Streamlit views, forms, charts, branded layout |
| Theme/config | `config/` | Constants, validated settings, design tokens, CSS, logo |
| Core | `core/` | Authentication, tokens, rate limits, permissions, validation, storage, backup, email, logging |
| Business rules | `services/` | Transactions, visibility, revisions, extraction, search, analytics |
| Persistence | `database/` | ORM models, engine/session lifecycle, Alembic migrations, schema initialisation |

Views do not bypass services for writes. State-changing services re-check
authorisation even when the UI hides an action.

## 4. Identity and sessions

- First-run setup creates the administrator only while the users table is
  empty. Production requires `OMNILOGY_SETUP_TOKEN`; the comparison is
  constant-time.
- Public registration creates `researcher` accounts only. Privileged roles are
  assigned by an administrator.
- Passwords are bcrypt hashes with cost 12. Password policy is 12+ characters
  with upper, lower, number and symbol, capped at 72 bytes for bcrypt.
- When `OMNILOGY_REQUIRE_EMAIL_VERIFICATION=true` (the production default), a
  new account cannot sign in until its email is verified. Verification tokens
  are random, single-use, hashed in the database, expiring and rate-limited.
- Password reset tokens are random, single-use, hashed, expiring and
  rate-limited. A successful reset marks the email verified, increments the
  user's `session_version` and invalidates outstanding links.
- `session_version` revokes all existing sessions on password change or reset.
  `get_current_user()` re-reads the user row on every request, enforces the
  idle timeout and rejects inactive/deleted accounts.
- Login failures are persisted in `login_attempts`. The account is locked after
  the configured number of failures in the window. Per-IP limits apply only
  when the hosting proxy exposes a client IP; per-account limits always apply.
- Account deletion verifies the password and typing `DELETE`, anonymises the
  profile and account identifiers, deletes memberships/bookmarks/notifications
  and authentication tokens, deactivates the account, and preserves research
  rows for provenance. The last active administrator cannot self-delete.

## 5. Data model

`Base.metadata` contains **32 application tables**; PostgreSQL adds Alembic's
`alembic_version` table. The earlier local schema had 30 tables; the production
phase added `auth_tokens` and `login_attempts`.

**Identity and organisation**
`users`, `user_profiles`, `organizations`, `organization_members`,
`notifications`, `activity_logs`

**Authentication and abuse prevention**
`auth_tokens`, `login_attempts`

**Research**
`repositories`, `repository_collaborators`, `research_contributions`,
`research_documents`, `document_extractions`, `research_locations`, `bookmarks`

**Knowledge organisation**
`tags`, `repository_tags`, `contribution_tags`, `entities`,
`entity_relationships`

**History and collaboration**
`revisions`, `revision_files`, `forks`, `contribution_proposals`,
`proposal_reviews`, `discussions`, `discussion_comments`, `content_reports`

**Museum**
`museum_collections`, `museum_objects`, `museum_attachments`

**System**
`schema_meta`

Key relationships:

- A `Repository` belongs to an owner and optionally an organisation; it owns
  contributions, documents, revisions, discussions, proposals and locations.
- A `ResearchDocument` has one extraction row and may point to a contribution.
  Replacing a file retires the old row (`is_current=False`) and creates a new
  version; files are not deleted.
- `Revision` stores JSON snapshots of tracked repository metadata plus optional
  file links. Revisions are append-only. Restoring old metadata records a new
  revision.
- `Fork` records the original repository, forked repository, actor and
  attribution text.
- `ProposalReview` records each editor decision; accepting does not mutate the
  proposed research.
- Accepted answers use `DiscussionComment.is_accepted`, not a separate foreign
  key.
- `MuseumAttachment` stores downloadable media; object images are fields on
  `MuseumObject`.
- `is_demo` flags exist on demo-capable research and museum rows.

## 6. Persistence and migrations

**SQLite (local/tests).** Foreign keys on, WAL journaling, 5-second busy timeout,
~12 MB page cache. `Base.metadata.create_all` plus idempotent column additions
keeps existing local databases usable. `SCHEMA_VERSION` is 2.

**PostgreSQL (production).** SQLAlchemy uses psycopg 3 with a bounded,
pre-ping connection pool, TLS (`sslmode=require` by default) and pool recycling.
Server-side prepared statements are disabled automatically for pooler hosts so
transaction-mode pooling cannot break statement names. `init_db()` runs Alembic
migrations under a transaction-scoped PostgreSQL advisory lock, so concurrent
app starts cannot race the schema and the lock survives a transaction-mode
pooler. An unversioned schema is only stamped when it exactly matches the
current application schema; otherwise startup refuses. `scripts/run_postgres_suite.py`
runs the full pytest suite against a real temporary PostgreSQL 16 server.

`session_scope()` commits explicitly and rolls back the whole operation on
failure. Services raise `ValidationError` for user-facing rule violations.

## 7. Storage abstraction

`core/storage.py` is the application-facing API. It delegates to:

| Backend | Use | Behaviour |
|---------|-----|-----------|
| `LocalStorageBackend` | Local development/tests | Files under `data/uploads`, atomic temp-file replace, path containment checks |
| `S3StorageBackend` | Production | Private Supabase Storage objects over the S3-compatible API, path-style addressing, private cache control, SHA-256 metadata |

Both backends address files by a validated relative POSIX key. No public object
URL or public ACL is created. Every download passes through OMNILOGY
permission checks. The S3 backend downloads one object to a private temporary
file for operations that need a local path and removes it afterwards.
`storage_health()` performs a real private write/read/delete probe for the
Settings system-health panel.

The S3 backend is restricted to the two configured private buckets
(`OMNILOGY_S3_UPLOAD_BUCKET` and `OMNILOGY_BACKUP_S3_BUCKET`). The application
never accepts a bucket name from a user, never creates public URLs and never
uses a Supabase `service_role` or `anon` JWT as an S3 credential.

**Storage ceiling.** Supabase Storage Free includes 1 GB of file storage, and
all objects in both buckets count against the same project allowance. OMNILOGY
applies a stricter **800 MB application ceiling** (`OMNILOGY_STORAGE_QUOTA_MB`)
covering the uploads bucket plus the backup bucket. Before a research upload or
repository copy is written, the backend performs a best-effort listing of both
buckets and rejects the write if it would exceed the ceiling. Administrators are
warned in Settings at the configured percentage (80% by default). The safeguard
never deletes research, never silently removes remote backups and never upgrades
a provider plan.

## 8. Document pipeline

1. Validate extension against the allowlist and MIME compatibility.
2. Read at most the configured limit (50 MB by default), rejecting larger files.
3. Check magic bytes for PDF, DOCX, PNG, JPEG, MP4 and GLB where applicable.
4. Generate a random stored name under `<repo-uuid>/<year>/<month>/`.
5. Normalise and validate the key; the local backend also asserts containment
   inside the upload root (path traversal defence).
6. Check the 800 MB application ceiling across the uploads and backup buckets,
   then write bytes through the configured backend, calculate SHA-256, create a
   database row.
7. Extract text locally:
   - PDF via PyMuPDF,
   - DOCX via python-docx,
   - TXT/CSV/Markdown directly.
   Images, video and 3D models may be stored but are not text-indexed.
8. Extraction status and errors are stored. A failed extraction never invents
   text.
9. Search and the assistant index only current public documents.

## 9. Search, comparison, classification and assistant

**Search** (`services/search_service.py`) builds a capped corpus (600
repositories, 1,200 documents, 15,000 characters per document) from public,
published, non-deleted repositories. Exact keyword matching checks metadata,
tags, authors/organisations and extracted text. TF-IDF (word 1–2 grams,
sublinear term frequency, 20,000 features) plus cosine similarity ranks lexical
similarity. Results are labelled **Exact keyword match** or **Similarity
suggestion**. A small inspectable dictionary expands selected query terms; no
embedding model, external API or hidden ranking signal is used.

**Comparison** accepts 2–5 accessible records and reports shared keywords,
metadata and pairwise TF-IDF similarity. The UI states that lexical similarity
is not scientific agreement.

**Classification** scores transparent domain keyword lists against metadata,
contributions and extracted text. It returns the best domain, confidence,
supporting terms, alternatives and a heuristic warning, or no suggestion when
evidence is insufficient.

**Assistant** retrieves public document passages with TF-IDF, at most five
passages and two per repository, and selects verbatim sentences. It labels the
result as extractive, lists source labels, and returns “no result” rather than
fabricating an answer or citation.

## 10. Authorisation

Rules live in `core/permissions.py` and are reused by services:

| Capability | Rule |
|------------|------|
| View repository | Administrator, owner/collaborator, or Public + Published |
| Edit repository/content | Administrator, owner or collaborator |
| Manage collaborators / delete repository | Owner or administrator |
| Review proposals | Repository editor or administrator |
| Moderate discussions/reports | Moderator or administrator |
| View private contribution | Repository editor, owner, collaborator or administrator |
| Public discovery | Public + Published + not deleted |

Deletion is soft: `is_deleted=True`, hidden from normal queries, retained for
administrators and provenance. Repository deletion requires typing the exact
title.

## 11. Backup and recovery

**Local mode** uses SQLite's online backup API and writes a ZIP containing the
consistent database copy, managed uploads/demo assets and `BACKUP_INFO.txt`.

**Production mode** writes a private ZIP containing:

- `database/rows.jsonl` — a logical dump of every application table, encoded
  type-safely, read inside a repeatable-read transaction;
- every managed object under `uploads/`;
- `database/manifest.json` — format, UTC time, dialect, row counts, file counts;
- `BACKUP_INFO.txt`.

In production the archive is uploaded to the separate private Supabase Storage
backup bucket. It contains personal data and password hashes, so it remains
private and is trimmed to the configured local retention count. Supabase Storage
Free caps a single file at 50 MB, so very large archives must be kept below that
provider limit or the deployment must move to a paid plan with operator
approval. Restore is explicit:

```powershell
python scripts/restore_backup.py --zip <archive.zip>
```

The restore initialises the schema, refuses any non-empty application table,
validates the manifest table set and file count, restores objects through the
configured backend, inserts rows in dependency order, verifies row counts and
resets PostgreSQL sequences. Objects are written before rows so a failed row
restore rolls back to an empty database and can be retried. See
[BACKUP_RECOVERY.md](BACKUP_RECOVERY.md).

## 12. Analytics and knowledge graph

Analytics queries public/published, non-deleted records and separates real from
demo counts. Domain distribution, trends, topics, contributors, geography and
revision activity are computed from actual rows; no seeded statistics are
displayed.

The knowledge graph reads typed entities and relationships, filters out
entities whose repository is not publicly discoverable, and renders a NetworkX
graph with Plotly. Creation is restricted to authenticated users;
repository-linked entities inherit that repository's visibility.

## 13. Resource profile

- Streamlit Community Cloud free limits: approximately 0.078–2 CPU cores,
  690 MB–2.7 GB memory, up to 50 GB ephemeral storage; apps sleep after 12 hours
  without traffic (provider figures, February 2024, subject to change).
- No local LLM, GPU or vector database.
- Capped search corpus and document text.
- On-demand charts and graph generation.
- PostgreSQL stores metadata; large uploads are in private Supabase Storage.
- Session/connection pools are bounded; migrations are serialised.

## 14. Known architectural limits

- Streamlit Community Cloud is a single-process, shared-resource platform with
  no uptime SLA; scale is bounded by the free app limits.
- Neon Free scales compute to zero after 5 minutes, so the first request may be
  slower. Free compute/storage quotas can suspend the database until the next
  billing period.
- Supabase Storage Free provides 1 GB of file storage and a 50 MB maximum file
  size. OMNILOGY's 800 MB application ceiling includes backups, leaving room for
  provider metadata and temporary objects. The database contains metadata, so
  the effective file allowance is separate from the 1 GB Neon database plan.
- Text extraction is local and basic; scanned PDFs require OCR outside this
  build.
- Search/classification/comparison/assistant are lexical and deliberately
  modest.
- There is no background worker, queue, antivirus scanner, 2FA, SSO or custom
  API gateway.
- Administrators can access private records for platform administration.
- Backups are manual unless the optional GitHub Actions backup workflow is
  scheduled; the free Neon plan also offers only a 6-hour point-in-time window
  and one manual snapshot.
