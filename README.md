# OMNILOGY

**One World. Infinite Discoveries.**

OMNILOGY is a local-first, **global research knowledge repository for non-technical
disciplines** — not a software-development, source-code or engineering-project platform. It is
built with Streamlit and SQLite for documenting humanity, history, life and the natural world on a
single low-resource computer: no Docker, Node, PostgreSQL, GPU, cloud account or paid AI service is
required. It is intended for researchers, students, institutions, museums, independent contributors
and anyone documenting knowledge across archaeology, natural history, biodiversity, cultural
heritage and related fields.

The application is functional and tested locally. It stores research records in SQLite, keeps
uploaded files on disk, enforces repository permissions server-side, and clearly labels all
fictional demonstration content.

> **Research integrity:** user submissions are unverified by default. OMNILOGY records provenance,
> review status and revision history; it does not establish scientific truth, verify citations, or
> replace peer review. Similar wording in a comparison is not evidence of agreement.

---

## Quick start (Windows)

Prerequisites: **Python 3.11** (verified with 3.11.9). From PowerShell in the project folder:

```powershell
py -3.11 -m venv .venv
Set-ExecutionPolicy -Scope Process Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

Open <http://localhost:8501>.

If `py` is unavailable, use `python -m venv .venv`. No `.env` file or database is required on first
run: OMNILOGY creates its data directories and schema automatically. To customise limits, copy
`.env.example` to `.env`.

### First launch

1. OMNILOGY detects that no accounts exist and shows the secure first-run setup.
2. Choose the first administrator's username, display name, email and password.
3. The password must be at least 12 characters with upper case, lower case, a number and a symbol.
4. Demonstration data is optional and enabled by default. It is fictional, labelled **DEMONSTRATION**
   everywhere, and can be removed later from **Settings → Administration** without deleting genuine
   records.

There is **no default password** and no credential is hard-coded.

---

## What is implemented

| # | Module | Working capability |
|---|--------|--------------------|
| 1 | Accounts and security | First-run administrator setup, sign-in by username/email, self-registration, bcrypt hashes, session timeout, password changes, roles, activation/deactivation, local audit log |
| 2 | Research repositories | Create/edit public or private repositories, publish/unpublish/archive, 21 non-technical research domains, tags, licences, organisations, collaborators, bookmarks, deletion with title confirmation |
| 3 | Contributions | 20 evidence types, sources, provenance, rights, research dates, review status, tags, private/public visibility, revision-tracked create/update/delete |
| 4 | Documents | PDF/DOCX/TXT/CSV/Markdown/image/video/GeoJSON/glTF uploads, SHA-256 integrity, local text extraction, previews, replacements, version numbers, retirement without deleting files |
| 5 | Discovery and search | Public-only corpus, exact keyword hits and TF-IDF lexical similarity labelled separately, filters for domain/author/tag/date, pagination, disclosed term expansion |
| 6 | Classification | Transparent keyword-evidence domain suggestions with supporting terms, confidence and an explicit heuristic warning |
| 7 | Comparison | Side-by-side comparison of 2–5 accessible records, shared terms, lexical similarity matrix and a non-equivalence disclaimer |
| 8 | Revision history | Append-only metadata revisions with field diffs, actor and timestamp; restoring an old version creates a new revision |
| 9 | Forks | Fork published public research into a private draft, with copied contributions, documents and attribution; only the fork owner edits it |
| 10 | Proposals and review | Community proposals, editor accept/reject/changes-requested reviews, reviewer notes and notifications; accepting a proposal does not silently rewrite research |
| 11 | Discussions and moderation | General and repository discussions, comments, accepted answers, locking/closing, content reports, moderator hide/restore and report resolution |
| 12 | Digital museum | Collections, object records, categories, context, provenance, rights, object images and downloadable scans/video/3D attachments |
| 13 | Knowledge graph | Typed entities and relationships, repository provenance, public visibility filtering, interactive Plotly network graph and relationship tables |
| 14 | Analytics | Public counts, domain distribution with demo/real split, publication trends, popular topics, contributor activity, geography and revision activity |
| 15 | Profiles and organisations | Public researcher profiles, ORCID/website validation, interests, organisation membership and affiliations, public organisation pages |
| 16 | Local research assistant | Public-document retrieval with TF-IDF, verbatim extractive passages and source links; no generative model or invented citations |

Additional system capabilities: managed local backups, schema initialisation/versioning, structured
logging, safe error handling, accessibility-aware contrast and a centralised black/orange design
system with an original SVG logo.

### Demonstration data

The optional seed creates fictional repositories, contributions, documents, organisations, museum
objects and accounts. Every record carries an `is_demo` flag and a **DEMONSTRATION —** title prefix.
Public analytics show real and demo counts separately. Removal deletes only demo records and demo
accounts/files, then leaves genuine data untouched.

---

## Data locations

| Path | Purpose |
|------|---------|
| `data/database/omnology.db` | SQLite database |
| `data/uploads/` | Managed research and museum files |
| `data/processed/` | Reserved for derived processing output |
| `data/backups/` | Portable ZIP backups (database + uploads) |
| `data/logs/omnology.log` | Local application log |
| `data/demo/` | Demonstration seed assets, if any |

Uploaded files are stored under random managed names, never as database BLOBs. Original names and
SHA-256 digests are retained in the database. Backups are created from **Settings → Administration**
and can be downloaded from the same page. Restore instructions are included inside each ZIP.

Treat `data/` and backups as private: they contain account records and uploaded research.

---

## Tests and verification

Run the automated suite from the project root:

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe -m pytest -q
```

Current recorded result: **58 passed** (2026-12-09) on Python 3.11.9 / Windows 11. The suite uses
an isolated temporary data directory and covers authentication, permissions and private isolation,
repository lifecycle, document extraction/replacement, search, classification, comparison, revisions,
forks, proposals, discussions/moderation, museum media, knowledge graph, analytics, demo removal,
profiles/organisations, backup creation and the local assistant.

A separate UI-driven end-to-end probe (`scripts/e2e_ui_probe.py`) completed **65 checks** against an
isolated installation, exercising first-run setup, both repositories, bookmarks, documents, revisions,
forks, search, comparison, assistant, museum, graph, organisations, profiles, registration, proposals,
notifications, discussions, moderation, collaborators, user administration, backup, demo lifecycle,
password change and visitor isolation through Streamlit widgets.

Static checks also pass:

```powershell
.\.venv\Scripts\python.exe -m compileall -q app.py components views services core database config tests
.\.venv\Scripts\ruff.exe check app.py components views services core database config tests --select F,E9
```

See [docs/TESTING.md](docs/TESTING.md) for scope and limitations, and
[docs/BUILD_PROGRESS.md](docs/BUILD_PROGRESS.md) for the module-by-module build record.

---

## Technology

- Python 3.11, Streamlit 1.68
- SQLite + SQLAlchemy 2.1
- PyMuPDF and python-docx for local text extraction
- scikit-learn TF-IDF, NumPy, pandas
- Plotly and NetworkX for charts and the knowledge graph
- Folium / streamlit-folium for optional maps
- bcrypt for passwords
- pytest for automated tests

CPU-first and low-memory by design: no local language model is loaded, no background worker is
required, and discovery caps the public corpus and document text it indexes.

---

## Project structure

```text
OMNILOGY/
├─ app.py                  # application shell, first-run gate and router
├─ .streamlit/config.toml  # Streamlit theme/upload configuration
├─ components/             # header, sidebar, cards, charts, forms
├─ config/                 # settings, constants, central theme/CSS/logo
├─ core/                   # auth, permissions, validation, storage, backup, logging
├─ database/               # 30-table schema, connection, idempotent initialisation
├─ views/                  # route renderers for every workspace area
├─ services/               # business rules and database operations
├─ tests/                  # 58 pytest tests in an isolated data directory
├─ scripts/                # manual AppTest/service smoke scripts
├─ docs/                   # architecture, security, user guide, build record, testing
├─ data/                   # local runtime data (git-ignored)
├─ requirements.txt
└─ requirements-dev.txt
```

---

## Documentation

- [User guide](docs/USER_GUIDE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Security and privacy](docs/SECURITY.md)
- [Testing](docs/TESTING.md)
- [Build progress and module status](docs/BUILD_PROGRESS.md)

## Scope and honest limitations

OMNILOGY is a **single-machine local application**. It is not hardened for direct exposure to the
public internet. It has no email verification, password reset service, two-factor authentication,
virus scanner, OCR pipeline, semantic embedding model or multi-user concurrency tuning. Private
records are visible to their owners, collaborators and administrators. Search, classification,
comparison and the assistant are transparent lexical tools, not substitutes for expert review.
See [docs/SECURITY.md](docs/SECURITY.md) for the full boundary.
