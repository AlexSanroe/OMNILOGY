# OMNILOGY Build Progress

**Build date:** 2026-12-09  
**Status:** functional local-first build complete through the 16 requested modules  
**Target:** Windows 11, Python 3.11.9, Streamlit 1.68, SQLite, CPU-only, low-memory

This record describes what was actually implemented and verified. It is not a claim that the
application is a production-hardened or internet-facing service.

---

## 1. Environment and foundation

| Item | Status |
|------|--------|
| Isolated virtual environment | Complete: `.venv`, Python 3.11.9 |
| Pinned dependencies | Complete: `requirements.txt`, verified installed versions |
| SQLite/SQLAlchemy layer | Complete: 30 tables, WAL, foreign keys, session scope |
| First-run schema creation | Complete: idempotent `init_db()`, `schema_meta` version 1 |
| Central theme and logo | Complete: black/orange design system, original SVG mark, custom sidebar/header |
| First-run administrator | Complete: no default credentials, password chosen at setup |
| Local files and backups | Complete: managed paths, SHA-256, ZIP database + uploads |
| Automated tests | Complete: 58 pytest tests passing, plus a 65-check UI-driven end-to-end probe |
| Documentation | Complete: README, architecture, security, user guide, testing, this record |

## 2. Module status

| # | Module | Status | Implementation summary | Test evidence |
|---|--------|--------|------------------------|---------------|
| 1 | Accounts and security | Complete | First-run admin, register/sign-in, bcrypt cost 12, roles, activation, password change, session timeout, audit log | `test_authentication.py` (6) |
| 2 | Research repositories | Complete | Create/edit, visibility, publish/archive, 21 non-technical domains, tags, collaborators, bookmarks, soft delete | `test_repositories_permissions.py` (10) |
| 3 | Contributions | Complete | 20 evidence types, provenance/sources/rights, review status, private/public, revision-tracked lifecycle | `test_contributions_storage.py` (9) |
| 4 | Documents | Complete | Allowlisted upload, signature checks, disk storage, SHA-256, local extraction, replace/retire/version | `test_documents_search.py` (6) |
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

## 3. Verification performed

### Automated tests

Command:

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe -m pytest -q
```

Recorded result:

```text
58 passed in 30.21s
```

The suite uses an isolated temporary data directory. It covers authentication, permissions/private
isolation, repository lifecycle, documents/extraction, search, classification, comparison,
revisions, forks, proposals, discussions/moderation, museum media, knowledge graph, analytics,
demo removal, profiles/organisations, backups, notifications, storage safety and assistant
retrieval.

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

## 5. Actual current data state

- `data/database/omnology.db` exists and contains the **30-table schema**.
- No user accounts exist yet.
- No demonstration or genuine research records are loaded.
- Therefore the next real launch correctly shows **first-run administrator setup**, not a default
  login.

## 6. Honest limitations

1. Local single-machine app; not hardened for public internet exposure.
2. No email verification, password reset, 2FA, login rate limiting or account lockout.
3. No OCR, antivirus scanning, encryption at rest or encrypted backups.
4. Search/classification/comparison/assistant are transparent lexical tools; they do not establish
   scientific truth, plagiarism, ownership or citation validity.
5. Administrators can access private records for administration.
6. No cross-browser automation, load testing or penetration testing. The UI-driven probe runs in
   Streamlit's test harness, not a real browser; a live browser check was performed manually.
7. SQLite is not a multi-server/high-concurrency database.
8. User research content is unverified by design; provenance and review labels are workflow aids.
9. The **65-check end-to-end probe is rigorous for the workflows it covers, but no finite test
   suite can prove the absence of every possible defect**. Treat the build as complete and verified
   for its documented local, single-machine scope.

## 7. Run and verify

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Open <http://localhost:8501> and follow first-run setup. For the full workflow see
[USER_GUIDE.md](USER_GUIDE.md); for the security boundary see [SECURITY.md](SECURITY.md); for test
scope see [TESTING.md](TESTING.md).
