# OMNILOGY Architecture

This document describes the implementation as built. OMNILOGY is a single-process Streamlit
application with a SQLite database and managed local files.

## 1. Request lifecycle

```text
Browser
  │  Streamlit websocket
  ▼
app.py
  ├─ set page config + inject central CSS/theme
  ├─ init_db() (idempotent, cached per process)
  ├─ no accounts?  ──► views/auth.py :: render_first_run()
  ├─ not signed in and not guest? ──► views/auth.py :: render_landing()
  ├─ resolve route from ?page=… (whitelist)
  ├─ render sidebar + header (components/)
  └─ dispatch to views/<route>.py :: render(current_user)
        └─ service functions
              └─ SQLAlchemy session / managed files
```

`app.py` catches `PermissionError` separately and shows a safe message for unexpected exceptions.
Details are written to `data/logs/omnology.log`; stack traces and secrets are not shown in the UI.

The router is deliberately explicit. Streamlit's default multipage `pages/` convention is avoided by
keeping render modules in `views/`; `views/*.py` are ordinary render modules imported by the shell.
Routes are:

`dashboard`, `repository`, `repositories`, `contribution`, `contributions`, `explore`, `museum`,
`knowledge`, `discussion`, `discussions`, `organization`, `organizations`, `researcher`,
`researchers`, `assistant`, `analytics`, `settings`.

All routes except `settings` are publicly viewable. Service-level authorization still restricts
private/draft data. `settings` requires an authenticated session.

## 2. Layers

| Layer | Location | Responsibility |
|-------|----------|----------------|
| Shell | `app.py` | Startup, first-run gate, route whitelist, error boundary |
| Presentation | `views/`, `components/` | Streamlit views, forms, charts, branded layout |
| Theme/config | `config/` | Constants, environment settings, design tokens, CSS, logo |
| Core | `core/` | Authentication, permissions, validation, storage, backup, logging, utilities |
| Business rules | `services/` | Transactions, visibility, revision recording, extraction, search, analytics |
| Persistence | `database/` | Declarative models, engine/session lifecycle, schema initialisation |

Views do not bypass services for writes. State-changing services re-check authorization even when
the UI already hides an action.

## 3. Data model (30 tables)

**Identity and organisation**
`users`, `user_profiles`, `organizations`, `organization_members`, `notifications`, `activity_logs`

**Research**
`repositories`, `repository_collaborators`, `research_contributions`, `research_documents`,
`document_extractions`, `research_locations`, `bookmarks`

**Knowledge organisation**
`tags`, `repository_tags`, `contribution_tags`, `entities`, `entity_relationships`

**History and collaboration**
`revisions`, `revision_files`, `forks`, `contribution_proposals`, `proposal_reviews`,
`discussions`, `discussion_comments`, `content_reports`

**Museum**
`museum_collections`, `museum_objects`, `museum_attachments`

**System**
`schema_meta`

Key relationships:

- A `Repository` belongs to an owner and optionally an organisation; it owns contributions,
  documents, revisions, discussions, proposals and locations.
- A `ResearchDocument` has one extraction row and may point to a contribution. Replacing a file
  retires the old row (`is_current=False`) and creates a new version; files are not deleted.
- `Revision` stores JSON snapshots of tracked repository metadata plus optional file links.
  Revisions are append-only. Restoring old metadata records a new revision.
- `Fork` records the original repository, forked repository, actor and attribution text.
- `ProposalReview` records each editor decision; accepting does not mutate the proposed research.
- Accepted answers use `DiscussionComment.is_accepted`, not a separate foreign key.
- `MuseumAttachment` stores downloadable media; object images are fields on `MuseumObject`.
- `is_demo` flags exist on demo-capable research and museum rows. Demo accounts use reserved
  usernames/emails so removal can target them precisely.

SQLite runs with foreign keys on, WAL journaling, a 5-second busy timeout and a ~12 MB page cache.
`session_scope()` commits explicitly and rolls back the whole operation on failure.

## 4. Permissions

Rules live in `core/permissions.py` and are reused by services:

| Capability | Rule |
|------------|------|
| View repository | Administrator, owner/collaborator, or Public + Published |
| Edit repository/content | Administrator, owner or collaborator |
| Manage collaborators / delete repository | Owner or administrator |
| Review proposals | Repository editor or administrator |
| Moderate discussions/reports | Moderator or administrator |
| View private contribution | Repository editor, owner, collaborator or administrator |
| Public discovery | Public + Published + not deleted; drafts and private records excluded |

Deletion is soft: `is_deleted=True`, hidden from normal queries, retained for administrators and
provenance. Repository deletion requires typing the exact title.

## 5. Document pipeline

1. Validate extension against the allowlist and validate MIME compatibility.
2. Read at most the configured limit (50 MB by default), rejecting larger files.
3. Check magic bytes for PDF, DOCX, PNG, JPEG, MP4 and GLB where applicable.
4. Generate a random stored name under `data/uploads/<repo-uuid>/<year>/<month>/`.
5. Resolve the target and assert it remains inside the upload root (path traversal defence).
6. Write bytes, calculate SHA-256, create a database row.
7. Extract text locally:
   - PDF via PyMuPDF,
   - DOCX via python-docx,
   - TXT/CSV/Markdown directly.
   Images, video and 3D models may be stored but are not text-indexed.
8. Extraction status and errors are stored. A failed extraction never invents text.
9. Search and the assistant index only extracted text from current public documents.

## 6. Search, comparison and classification

**Search** (`services/search_service.py`)

- Builds a capped corpus (600 repositories, 1,200 documents, 15,000 characters per document) from
  public, published, non-deleted repositories.
- Exact keyword matching checks repository metadata, tags, author/organisation and extracted text.
- TF-IDF (word 1–2 grams, sublinear term frequency, 20,000 features) + cosine similarity ranks
  lexical similarity.
- Results are labelled **Exact keyword match** or **Similarity suggestion**.
- A small inspectable dictionary expands selected query terms; expansions are shown to the user.
- No embedding model, external API or hidden ranking signal is used.

**Comparison** (`services/comparison_service.py`)

- Accepts 2–5 records the current user may view.
- Reports shared keywords, metadata and pairwise TF-IDF cosine similarity.
- The UI and result object state that lexical similarity is not scientific agreement.

**Classification** (`services/classification_service.py`)

- Scores transparent domain keyword lists against metadata, contributions and extracted text.
- Returns the best domain, confidence, supporting terms, alternatives and a heuristic warning.
- Returns no suggestion when evidence is insufficient. It is not a trained classifier.

**Assistant** (`services/assistant_service.py`)

- Retrieves public document passages with TF-IDF, at most five passages and two per repository.
- Selects verbatim sentences; labels the result as extractive, never generative.
- Lists repository, author, document and passage for every result.
- Returns “no result” rather than fabricating an answer or citation.
- Only the `local_extractive` provider is implemented.

## 7. Analytics and knowledge graph

Analytics queries public/published, non-deleted records and separates real from demo counts.
Domain distribution, trends, topics, contributors, geography and revision activity are computed from
actual rows; no seeded statistics are displayed.

The knowledge graph reads typed entities and relationships, filters out entities whose repository is
not publicly discoverable, and renders a NetworkX graph with Plotly. Creation is restricted to
authenticated users; repository-linked entities inherit that repository's visibility.

## 8. Backup and schema evolution

`create_backup()` uses SQLite's online backup API to copy a consistent database into a temporary
file, then writes a ZIP containing:

- `database/omnology.db`
- managed uploads and demo assets
- `BACKUP_INFO.txt` with UTC time and restore instructions

Backups are trimmed to the configured retention count (default 5). The ZIP stays local until an
administrator explicitly downloads it.

`schema_meta` stores schema version 1. `init_db()` is idempotent and creates missing tables. There
are no destructive migrations in this build; future schema changes must add an explicit migration
function and bump `SCHEMA_VERSION`.

## 9. Resource profile

Designed for an i3 / 8 GB / integrated-GPU Windows machine:

- SQLite, no server process.
- No local LLM, GPU or vector database.
- Capped search corpus and document text.
- On-demand charts and graph generation.
- Streamlit caching only for database initialisation; page sessions are short-lived.
- Uploaded files are streamed/read through managed helpers rather than stored in the database.

## 10. Known architectural limits

- Single-node, single-process deployment; SQLite is not intended for high-concurrency multi-server use.
- Streamlit reruns the script per interaction, so very large result sets are capped rather than paged
  at the database cursor level.
- Text extraction is local and basic; scanned PDFs require OCR outside this build.
- No email service, password reset, 2FA, antivirus or OS-level encryption.
- Search/classification/comparison/assistant are lexical and intentionally modest.
- Administrators can access private records for platform administration.
