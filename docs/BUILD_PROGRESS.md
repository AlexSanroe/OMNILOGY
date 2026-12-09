# OMNILOGY Build Progress

**Build date:** 2026-12-09  
**Storage migration verified:** 2026-12-10
**Status:** 16-module local build complete; production transition implemented and locally
verified; **not publicly deployed** because no end-to-end provider deployment has been performed
**Target:** Windows 11, Python 3.11.9, Streamlit 1.68, SQLite (development) and PostgreSQL 16
(production), CPU-only, low-memory

This record describes what was actually implemented and verified. It is not a claim that the
application is publicly available, certified or free of defects. See
[TESTING.md](TESTING.md) for the test evidence and [DEPLOYMENT.md](DEPLOYMENT.md) for the
operator runbook.

---

## 1. Environment and foundation

| Item | Status |
|------|--------|
| Isolated virtual environment | Complete: `.venv`, Python 3.11.9 |
| Pinned dependencies | Complete: `requirements.txt`, verified installed versions |
| SQLite/SQLAlchemy layer | Complete: 30-table original schema, WAL, foreign keys, session scope |
| Production PostgreSQL layer | Complete: PostgreSQL 16 + psycopg 3, pooled TLS engine, Alembic baseline, `schema_meta` v2 |
| Central theme and logo | Complete: black/orange design system, original SVG mark, custom sidebar/header |
| First-run administrator | Complete: no default credentials, password chosen at setup, production setup token |
| Local files and backups | Complete: managed paths, SHA-256, ZIP database + uploads; production logical JSONL + private Supabase Storage |
| Authentication recovery | Complete: email verification, reset, lockout, rate limits, session revocation, deletion |
| Private object storage | Complete: local + Supabase S3 adapters, private cache headers, health probe, 800 MB ceiling |
| Automated tests | Complete: 86 pytest tests (83 + 3 skipped locally; 86 on PostgreSQL), plus 65 E2E checks |
| Documentation | Complete: README, architecture, security, privacy template, deployment, backup/recovery, provider evaluation, testing, this record |

## 2. Module status

| # | Module | Status | Implementation summary | Test evidence |
|---|--------|--------|------------------------|---------------|
| 1 | Accounts and security | Complete | First-run admin + setup token, register/sign-in, bcrypt cost 12, roles, activation, password change, session timeout/version, email verification, password reset, lockout/rate limits, account deletion, audit log | `test_authentication.py` (6), `test_auth_production.py` (10) |
| 2 | Research repositories | Complete | Create/edit, visibility, publish/archive, 21 non-technical domains, tags, collaborators, bookmarks, soft delete | `test_repositories_permissions.py` (10) |
| 3 | Contributions | Complete | 20 evidence types, provenance/sources/rights, review status, private/public, revision-tracked lifecycle | `test_contributions_storage.py` (9) |
| 4 | Documents | Complete | Allowlisted upload, signature checks, local/private S3 storage, SHA-256, local extraction, replace/retire/version | `test_documents_search.py` (6), `test_s3_storage.py` (7) |
| 5 | Search and discovery | Complete | Public-only corpus, exact keyword + TF-IDF similarity labels, filters, pagination, disclosed expansion | `test_documents_search.py`; `test_classification_comparison.py` |
| 6 | Classification | Complete | Transparent keyword evidence, confidence, supporting terms, heuristic disclaimer | `test_classification_comparison.py` (6) |
| 7 | Comparison | Complete | 2–5 records, shared terms, pairwise lexical similarity, non-equivalence disclaimer | `test_classification_comparison.py` |
| 8 | Revision history | Complete | Append-only metadata revisions, field diffs, actor/time, restore creates new revision | `test_revisions_assistant_profiles.py` (5) |
| 9 | Forks | Complete | Public published source → private draft fork, copies evidence/documents, attribution | `test_repositories_permissions.py` |
| 10 | Proposals and review | Complete | Proposal types, editor decisions, reviewer comments, notifications, no silent research mutation | `test_collaboration.py` (8) |
| 11 | Discussions/moderation | Complete | General/repository threads, questions, accepted answers, locking, reports, hide/restore | `test_collaboration.py` |
| 12 | Digital museum | Complete | Collections, objects, provenance/rights, primary images, additional media attachments | `test_museum_graph_analytics.py` (6) |
| 13 | Knowledge graph | Complete | Typed entities/relationships, provenance, privacy filtering, Plotly/NetworkX graph | `test_museum_graph_analytics.py` |
| 14 | Analytics | Complete | Public counts, domain split real/demo, trends, topics, contributors, geography, revisions | `test_museum_graph_analytics.py` |
| 15 | Profiles/organisations | Complete | Public profiles, ORCID/URL validation, affiliations, organisation pages and membership | `test_revisions_assistant_profiles.py` |
| 16 | Local assistant | Complete | Public-document TF-IDF retrieval, verbatim extracts, source labels, no generative model | `test_revisions_assistant_profiles.py` |

Additional completed surfaces: dashboard, global route shell, public landing/guest mode, settings,
administrator user management, content moderation, backup/download, map visualisation and demo
management.

Production infrastructure (not a new research module): PostgreSQL/Alembic migrations, pooled
connections, private Supabase Storage, email delivery, database-backed abuse limits, portable
backup/restore CLI, 800 MB storage ceiling, production readiness gate, system-health panel,
CI/backup workflow configuration.

## 3. Verification performed

### Automated tests

Command:

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe -m pytest -q
```

Recorded results for this build:

```text
SQLite/local:   83 passed, 3 skipped in 45.17s
PostgreSQL 16:  86 passed in 153.47s (0:02:33)
```

The 3 SQLite skips are PostgreSQL-only concurrency tests. The suite uses an isolated temporary
data directory. It covers authentication, email verification/reset, rate limits, account deletion,
permissions/private isolation, repository lifecycle, documents/extraction, search, classification,
comparison, revisions, forks, proposals, discussions/moderation, museum media, knowledge graph,
analytics, demo removal, profiles/organisations, backups, notifications, storage safety,
S3-compatible adapters, storage-ceiling enforcement, production configuration and assistant
retrieval.

Additional production evidence:

- `scripts/run_postgres_suite.py`: full suite against a real temporary PostgreSQL 16 server.
- `scripts/verify_backup_restore.py`: production backup restored into a separate empty database,
  document bytes/SHA-256 matched, second restore refused. Result: `BACKUP_RESTORE_OK`.
- `test_s3_storage.py`: private object round trip, local temp copy, copy/delete, health probe,
  traversal/size limits, combined uploads-plus-backups ceiling enforcement and backup-bucket
  isolation against an in-process S3-compatible server.
- `test_concurrency.py`: parallel registration, exactly one successful token use, concurrent
  failure counting on PostgreSQL.

### Static checks

```text
python -m compileall ...                              PASS
ruff check ... --select F,E9                          All checks passed
import app and all view modules                       PASS
```

### Streamlit AppTest smoke

`scripts/smoke_flows.py` (temporary data directory):

- First-run page rendered with the expected administrator setup fields.
- Administrator creation succeeded.
- Optional demo seed reported: “Fictional demonstration research loaded and clearly labelled.”
- All top-level routes rendered with **no AppTest exceptions**:
  `explore`, `repositories`, `contributions`, `museum`, `knowledge`, `discussions`,
  `organizations`, `researchers`, `assistant`, `analytics`, `settings`, `dashboard`.

`scripts/smoke_details.py` rendered repository, contribution, museum object (including media
attachment), discussion, organisation, researcher and settings detail views with no page errors.

### UI-driven end-to-end probe

`scripts/e2e_ui_probe.py` drives an isolated temporary installation entirely through Streamlit
widgets (AppTest), then reads the database back only to confirm each UI action persisted. It
completed **65 checks with no exceptions**, including:

- first-run administrator creation, sign-out/sign-in, password change and re-authentication;
- two public repositories plus a third disposable one created through the UI;
- repository bookmark toggle and contribution creation/review-status change, public contribution
  detail;
- document upload with text extraction, hash verification, replacement with prior-version
  retention, retirement and preview handling;
- research location creation with valid `0, 0` coordinates;
- revision restore (appends a new revision), fork to private draft with copied documents;
- public search finding extracted text, side-by-side comparison, local extractive assistant;
- classification evidence panel, repository metadata edit with revision, publish/archive,
  visibility flip, republish and soft deletion;
- museum collection creation, object creation with image, object edit, search/filter and media
  attachment;
- knowledge-graph entity and relationship creation on a previously empty graph;
- organisation creation with founder membership, researcher profile edit, avatar upload and
  public profile rendering;
- registration of a second researcher, organisation membership and affiliation;
- community proposal submission and owner review decision;
- research-question discussion, reply, accepted answer, lock/unlock, repository-scoped discussion
  creation and notification mark-all-read;
- content report submission by a second user and moderator resolution;
- collaborator add/remove plus a collaborator adding research content;
- user role/status administration, backup ZIP creation;
- demonstration-data load and removal preserving genuine records;
- visitor public access and private-fork isolation after guest entry.

Static checks were re-run after the final fixes:

```text
python -m compileall ...                              PASS
ruff check ... --select F,E9                          All checks passed
pip check                                             No broken requirements found
```

### Live server check

The app was started headless on `127.0.0.1:8501`; it returned HTTP 200 and the first-run setup page
rendered in the desktop browser with the branded layout, administrator fields and no framework
toolbar artifacts.

### Manual service smoke

A temporary seeded database exercised repository listing, search, filters, similar research,
comparison, analytics, knowledge graph, museum, discussions, researchers and assistant retrieval
without exceptions. The real project database was then left clean (no accounts and no demo data) so
the next launch shows first-run setup.

### Demo lifecycle

Recorded seed/removal result:

```text
seed:   7 repositories, 2 museum objects, 3 demo accounts
remove: 7 repositories, 2 museum objects, 3 demo accounts, 8 files
after:  no demo data, no users, genuine-data paths untouched
```

## 4. Issues found and fixed during validation

- `list_repositories()` calls passed an unsupported `limit` argument; corrected to `per_page`.
- Researcher public profile failed with `DetachedInstanceError` on lazy `organization`/owner loads;
  eager loading added.
- Contribution/repository tag relationships returned stale cached `tags` after updates; the service
  now expires the relationship after link changes.
- Backup listing passed a float timestamp to the date formatter; converted to a datetime.
- A museum test initially used a PDF attachment signature that the storage validator correctly
  rejected; the fixture now uses valid text content.
- Unused imports and dead variables were removed; static checks now pass.
- The brand could be clipped beneath Streamlit's fixed 60 px header; top padding was raised to
  4.4 rem desktop / 4.2 rem mobile.
- Login performed a no-op `last_login_at` self-assignment; the timestamp is now written only by
  `authenticate()`.
- Repository creation had an odd latitude conditional that could discard legitimate zero
  coordinates; values are now passed through directly and a regression test covers `0, 0`.
- The knowledge-graph add-entity/relationship forms disappeared on an empty graph; the forms now
  render in the empty state.
- The museum object detail page referenced a non-existent attachment `description` attribute and
  crashed after an attachment was added; the invalid field was removed.
- Museum objects had no edit UI; a validated edit form now updates title, category, description,
  context, location, source, rights and related repository.
- Discussion locking was applied ad hoc in the view. It now goes through a validated service
  function with audit logging, and repository editors receive the moderation controls the service
  already allowed.
- `change_password` mutated a possibly stale/detached ORM instance; it now reloads the user row
  before verifying and writing the new hash, with a detached-user regression test.
- The discussions page referenced `can_moderate` without importing it; the missing import was
  added.
- Document preview, museum media and repository settings detail paths were exercised by the E2E
  probe and their wording/behaviour confirmed.

Production-transition issues found and fixed:

- Alembic left an `alembic_version` table after a test reset; initialisation now removes that
  orphan bookkeeping table before rebuilding the baseline.
- Verification/reset token consumption was read-then-write; it now uses a database row lock so a
  single-use token cannot be claimed twice under concurrency.
- An invalid new password consumed the reset token before validation; validation now runs first.
- The production readiness gate ran after database initialisation; it now runs before it, so an
  incomplete deployment cannot touch/migrate the database.
- The Settings/footer copy still described a local-only filesystem in production; it now reflects
  PostgreSQL/Supabase Storage and global/local mode.
- Restore only checked for existing users; it now refuses any non-empty application table and
  validates the manifest file count before writing rows.
- Added CLI path bootstrapping so `python scripts/restore_backup.py` works from the repository
  root on Windows.

## 5. Actual current data state

- `data/database/omnology.db` exists. The local startup upgrade added the
  `email_verified`/`session_version` columns and moved it to **schema version 2** without deleting
  rows.
- The database contains **32 application tables** after the local upgrade.
- It currently contains one real administrator account and clearly labelled demonstration
  accounts/repositories. Existing user data was preserved; no accounts, repositories or files were
  removed during validation.
- Because accounts already exist, the local app opens the sign-in/landing flow rather than first-run
  setup. A fresh empty database still shows first-run setup.
- No production Neon database or Supabase Storage object has been created by the application; the
  operator has created an empty Supabase project for later credentialed verification.

## 6. Honest limitations

1. No public deployment exists yet: real Streamlit Cloud, Neon and Brevo accounts/credentials are
   absent, and no live Supabase Storage integration test has run. The app is not publicly
   available.
2. No independent penetration test, load test, cross-browser automation, accessibility
   certification, SOC 2/ISO audit or uptime measurement. The E2E probe uses Streamlit's harness,
   not a real browser.
3. Free-tier availability is bounded by Streamlit hibernation/resource limits, Neon scale-to-zero
   and quotas, Supabase Storage's 1 GB/50 MB-per-file allowance and Brevo's 300/day email cap. No
   SLA on the free plans.
4. Per-IP auth limits depend on a trustworthy proxy header; Streamlit Community Cloud's exposed
   client IP is unverified. Per-account limits are reliable.
5. No OCR, antivirus scanning, client-side encryption, encrypted backup archives, 2FA, SSO or
   custom WAF.
6. Administrators can access private records for administration.
7. Search/classification/comparison/assistant are transparent lexical tools; they do not establish
   scientific truth, plagiarism, ownership or citation validity.
8. User research content is unverified by design; provenance and review labels are workflow aids.
9. The suite and 65-check probe are rigorous for the workflows they cover, but no finite test suite
   can prove the absence of every possible defect.

## 7. Run and verify

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Open <http://localhost:8501> and follow first-run setup. For the full workflow see
[USER_GUIDE.md](USER_GUIDE.md); for the security boundary see [SECURITY.md](SECURITY.md); for test
scope see [TESTING.md](TESTING.md).

## 8. Production transition (2026-12-09)

Implemented and locally verified:

| Area | Delivered | Evidence |
|------|-----------|----------|
| PostgreSQL | psycopg 3, pooled TLS engine, health check, Alembic baseline under a transaction-scoped advisory lock, schema v2 | 86 tests on real PostgreSQL 16; 32 application tables + `alembic_version` |
| Authentication | Email verification, password reset, hashed single-use tokens with row locks, session versioning, lockout and DB-backed limits, setup-token first-run gate | `test_auth_production.py` (10), `test_concurrency.py` (3) |
| Account lifecycle | Password-verified deletion, anonymisation, research retention, last-admin protection | `test_auth_production.py` |
| Storage | Local + private Supabase S3 backends, path-style addressing, checksum compatibility, path/size validation, temp-file downloads, private cache headers, health probe, 800 MB uploads-plus-backups ceiling | `test_s3_storage.py` (7) |
| Email | SMTP/STARTTLS delivery, console transport only for local/test, production refusal of console | Auth tests mock delivery; no real provider delivery claimed |
| Backups | Production JSONL + uploads ZIP, manifest, private Supabase S3 backup upload, empty-database restore CLI, sequence reset, non-empty/file-count protection | `verify_backup_restore.py` → `BACKUP_RESTORE_OK`; `test_production_backup.py` |
| Deployment guard | Production refuses to start without PostgreSQL, TLS, Supabase S3 credentials/buckets, HTTPS, SMTP/STARTTLS, secret key and a separate backup bucket; first run requires setup token | `test_production_config.py` (6) |
| Operations UI | Verification status, deletion, backup text, database/storage health, configuration warnings | E2E/settings smoke; `views/settings.py` |
| Docs/config | `.env.example`, deployment, backup/recovery, privacy template, provider evaluation, CI/backup workflows | This documentation set |
| Zero-budget providers | Streamlit Community Cloud, Neon Free, Supabase Storage Free, Brevo Free limits checked against current public docs | [PROVIDER_EVALUATION.md](PROVIDER_EVALUATION.md) |

Not delivered / not claimed:

- A public URL or a live provider deployment.
- Real cloud email delivery, live Supabase Storage integration or real Neon connection.
- GitHub Actions execution of CI/backup workflows.
- Paid upgrades, custom domains, SLAs or provider support.
- Legal review of the privacy template or terms of service.

The production transition is therefore **implemented, locally verified and ready for a
credentialed deployment**, not publicly launched.
