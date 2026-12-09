# OMNILOGY

**One World. Infinite Discoveries.**

OMNILOGY is a research knowledge repository for **non-technical disciplines** — not a
software-development, source-code or engineering-project platform. It is built with Streamlit and
supports two configurations:

- **Local-first development:** SQLite and managed local files on one low-resource computer.
- **Production profile:** PostgreSQL, private Supabase Storage object storage, HTTPS, email
  verification, password reset, database-backed abuse limits and portable backups.

The production profile is implemented and locally verified. **There is no public OMNILOGY URL yet**:
real Streamlit Community Cloud, Neon, Supabase Storage and Brevo credentials have not been supplied
for live integration testing, so the app has not been deployed. The application deliberately locks
itself when production configuration is incomplete.

> **Research integrity:** user submissions are unverified by default. OMNILOGY records provenance,
> review status and revision history; it does not establish scientific truth, verify citations, or
> replace peer review. Similar wording in a comparison is not evidence of agreement.

---

## Quick start (local, Windows)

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

No `.env`, cloud account or database server is required for local use. OMNILOGY creates its data
directories and schema automatically. To customise limits, copy `.env.example` to `.env`.

### First launch on an empty database

1. OMNILOGY detects that no accounts exist and shows secure first-run setup.
2. Choose the first administrator's username, display name, email and password.
3. The password must be at least 12 characters with upper case, lower case, a number and a symbol.
4. Demonstration data is optional, fictional, labelled **DEMONSTRATION** everywhere, and removable
   later from **Settings → Administration** without deleting genuine records.

There is **no default password** and no credential is hard-coded.

---

## Production deployment

The zero-budget reference stack is:

| Layer | Provider |
|-------|----------|
| App hosting | Streamlit Community Cloud |
| PostgreSQL | Neon Free |
| Private uploads + backups | Supabase Storage Free (private buckets) |
| Verification/reset email | Brevo Free (SMTP) |
| Source/CI/optional backup | GitHub |

Read the full runbook: **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)**. It covers Neon pooling/TLS,
private Supabase Storage buckets and S3 access keys, Brevo sender verification, the exact Streamlit
secrets template, first-run setup-token handling, post-deploy verification, backup and rollback.

Production startup is fail-closed. If PostgreSQL, Supabase Storage S3 settings, HTTPS public URL,
SMTP, a 32+ character secret key or the separate private backup bucket is missing, the app shows the
blocking issues and stops before initialising the database. First-run administrator creation
additionally requires `OMNILOGY_SETUP_TOKEN`.

### Current status

- Production code, migrations, storage abstraction, authentication flows, backup/restore CLI,
  readiness guard and documentation are implemented.
- The full suite passes locally on SQLite and on a real PostgreSQL 16 server.
- The Supabase Storage adapter is tested against a real S3-compatible server (`moto`), not a live
  Supabase project. The live endpoint, credentials and bucket permissions require operator
  verification.
- Email delivery is tested through mocks/console, not a live Brevo account.
- No public deployment, verified live provider integration, live email delivery or cloud backup
  exists yet.
- The application enforces an **800 MB storage ceiling** across uploads and private backups. It
  refuses new uploads above the ceiling, warns administrators at 80%, never deletes research and
  never upgrades billing.

---

## What is implemented

| # | Module | Working capability |
|---|--------|--------------------|
| 1 | Accounts and security | First-run admin + setup token, register/sign-in, bcrypt cost 12, roles, activation, password change, session timeout/version, email verification, password reset, lockout/rate limits, account deletion, audit log |
| 2 | Research repositories | Create/edit public or private repositories, publish/unpublish/archive, 21 non-technical research domains, tags, licences, organisations, collaborators, bookmarks, deletion with title confirmation |
| 3 | Contributions | 20 evidence types, sources, provenance, rights, research dates, review status, tags, private/public visibility, revision-tracked create/update/delete |
| 4 | Documents | PDF/DOCX/TXT/CSV/Markdown/image/video/GeoJSON/glTF uploads, SHA-256 integrity, local or private Supabase Storage, text extraction, previews, replacements, versions, retirement without deleting files |
| 5 | Discovery and search | Public-only corpus, exact keyword hits and TF-IDF lexical similarity labelled separately, filters for domain/author/tag/date, pagination, disclosed term expansion |
| 6 | Classification | Transparent keyword-evidence domain suggestions with supporting terms, confidence and an explicit heuristic warning |
| 7 | Comparison | Side-by-side comparison of 2–5 accessible records, shared terms, lexical similarity matrix and a non-equivalence disclaimer |
| 8 | Revision history | Append-only metadata revisions with field diffs, actor and timestamp; restoring an old version creates a new revision |
| 9 | Forks | Fork published public research into a private draft, with copied contributions, documents and attribution; only the fork owner edits it |
| 10 | Proposals and review | Community proposals, editor accept/reject/changes-requested reviews, reviewer notes and notifications; accepting does not silently rewrite research |
| 11 | Discussions and moderation | General and repository discussions, comments, accepted answers, locking/closing, content reports, moderator hide/restore and report resolution |
| 12 | Digital museum | Collections, object records, categories, context, provenance, rights, object images and downloadable scans/video/3D attachments |
| 13 | Knowledge graph | Typed entities and relationships, repository provenance, public visibility filtering, interactive Plotly network graph and relationship tables |
| 14 | Analytics | Public counts, domain distribution with demo/real split, publication trends, popular topics, contributor activity, geography and revision activity |
| 15 | Profiles and organisations | Public researcher profiles, ORCID/website validation, interests, organisation membership and affiliations, public organisation pages |
| 16 | Local research assistant | Public-document retrieval with TF-IDF, verbatim extractive passages and source links; no generative model or invented citations |

Additional system capabilities: PostgreSQL/Alembic migrations, private Supabase Storage, email
verification and password reset, persistent abuse limits, portable production backup/restore,
system-health and storage-capacity panel, structured logging, safe error handling and a centralised
black/orange design system.

### Demonstration data

The optional seed creates fictional repositories, contributions, documents, organisations, museum
objects and accounts. Every record carries an `is_demo` flag and a **DEMONSTRATION —** title prefix.
Public analytics show real and demo counts separately. Removal deletes only demo records and demo
accounts/files, then leaves genuine data untouched.

---

## Data locations

| Path / store | Purpose |
|--------------|---------|
| Local `data/database/omnology.db` | SQLite development database |
| Local `data/uploads/` | Managed files when `OMNILOGY_STORAGE_BACKEND=local` |
| Local `data/processed/` | Reserved for derived processing output |
| Local `data/backups/` | Local ZIP archives; production archives are also uploaded to private Supabase Storage |
| Local `data/logs/omnology.log` | Application log |
| Neon PostgreSQL | Production metadata, accounts, audit, revisions and tokens |
| Private Supabase Storage uploads bucket | Production managed files |
| Private Supabase Storage backups bucket | Production logical backup archives |

Uploaded files use random managed keys, never database BLOBs. Original names and SHA-256 digests are
retained in the database. Production never treats the Streamlit filesystem as durable.

Treat `data/`, database dumps and backups as private: they contain account records and research.

---

## Tests and verification

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe -m pytest -q
```

Recorded on 2026-12-10:

```text
SQLite/local:   83 passed, 3 skipped in 45.17s
PostgreSQL 16:  86 passed in 153.47s (0:02:33)
```

The 3 SQLite skips are PostgreSQL-only concurrency tests. The suite uses an isolated temporary data
directory and covers authentication, verification/reset, rate limits, account deletion, permissions
and private isolation, repository lifecycle, document extraction/replacement, search,
classification, comparison, revisions, forks, proposals, discussions/moderation, museum media,
knowledge graph, analytics, demo removal, profiles/organisations, backups, S3-compatible storage
adapters, storage-ceiling enforcement, production configuration and the local assistant.

Additional evidence:

- `scripts/run_postgres_suite.py` runs the full suite against a real temporary PostgreSQL 16 server.
- `scripts/verify_backup_restore.py` creates a production backup, restores it into a separate empty
  PostgreSQL database through `scripts/restore_backup.py`, matches document bytes/SHA-256 and
  confirms a second restore is refused. Result: `BACKUP_RESTORE_OK`.
- `scripts/e2e_ui_probe.py` completed **65 checks** through Streamlit widgets, covering first-run
  setup, repositories, documents, revisions, forks, search, comparison, assistant, museum, graph,
  organisations, profiles, registration, proposals, notifications, discussions, moderation,
  collaborators, user administration, backup, demo lifecycle and visitor isolation.
- Static checks: compileall and Ruff `E9,F` pass.

See [docs/TESTING.md](docs/TESTING.md) for scope and limitations, and
[docs/BUILD_PROGRESS.md](docs/BUILD_PROGRESS.md) for the module-by-module build record.

---

## Technology

- Python 3.11, Streamlit 1.68
- SQLite + SQLAlchemy 2.1 for local development
- PostgreSQL 16 + psycopg 3 + Alembic for production
- Supabase Storage via boto3/S3 API (private buckets only, path-style Supabase endpoint)
- PyMuPDF and python-docx for local text extraction
- scikit-learn TF-IDF, NumPy, pandas
- Plotly and NetworkX for charts and the knowledge graph
- Folium / streamlit-folium for optional maps
- bcrypt for passwords
- pytest and moto for automated tests

CPU-first and low-memory by design: no local language model is loaded, no background worker is
required, and discovery caps the public corpus and document text it indexes.

---

## Project structure

```text
OMNILOGY/
├─ app.py                       # startup gate, routing, error boundary
├─ .streamlit/config.toml       # Streamlit theme/upload configuration
├─ .github/workflows/           # PostgreSQL CI + manual production backup
├─ alembic.ini                  # PostgreSQL migration entry point
├─ components/                  # header, sidebar, cards, charts, forms
├─ config/                      # settings, constants, central theme/CSS/logo
├─ core/                        # auth, tokens, rate limit, storage, backup, email
├─ database/                    # 32-table schema, engine, migrations, initialisation
├─ views/                       # route renderers for every workspace area
├─ services/                    # business rules and database operations
├─ tests/                       # 86 pytest tests in isolated data directories
├─ scripts/                     # E2E, PostgreSQL, backup/restore, smoke diagnostics
├─ docs/                        # architecture, security, privacy, deployment, testing
├─ data/                        # local runtime data (git-ignored)
├─ requirements.txt
└─ requirements-dev.txt
```

---

## Documentation

- [User guide](docs/USER_GUIDE.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Security and privacy](docs/SECURITY.md)
- [Privacy template](docs/PRIVACY.md)
- [Production deployment](docs/DEPLOYMENT.md)
- [Backup and recovery](docs/BACKUP_RECOVERY.md)
- [Provider free-tier evaluation](docs/PROVIDER_EVALUATION.md)
- [Testing](docs/TESTING.md)
- [Build progress and module status](docs/BUILD_PROGRESS.md)

## Scope and honest limitations

OMNILOGY is production-configured but **not publicly deployed or independently security-certified**.
It has no 2FA/SSO, antivirus scanner, OCR pipeline, client-side encryption, WAF, load-test evidence
or uptime SLA. Free-tier hosting has hibernation, scale-to-zero, storage, per-file, email and compute
quotas; Supabase Storage Free caps individual files at 50 MB and total file storage at 1 GB, so the
application keeps its own 800 MB ceiling including backups. Per-IP rate limiting on Community Cloud
is unverified. Private records are visible to their owners, collaborators and administrators. Search,
classification, comparison and the assistant are transparent lexical tools, not substitutes for
expert review.

See [docs/SECURITY.md](docs/SECURITY.md), [docs/PROVIDER_EVALUATION.md](docs/PROVIDER_EVALUATION.md)
and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for the full boundary.
