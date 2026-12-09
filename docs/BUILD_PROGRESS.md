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
| Automated tests | Complete: 54 pytest tests passing |
| Documentation | Complete: README, architecture, security, user guide, testing, this record |

## 2. Module status

| # | Module | Status | Implementation summary | Test evidence |
|---|--------|--------|------------------------|---------------|
| 1 | Accounts and security | Complete | First-run admin, register/sign-in, bcrypt cost 12, roles, activation, password change, session timeout, audit log | `test_authentication.py` (5) |
| 2 | Research repositories | Complete | Create/edit, visibility, publish/archive, 19 domains, tags, collaborators, bookmarks, soft delete | `test_repositories_permissions.py` (9) |
| 3 | Contributions | Complete | 20 evidence types, provenance/sources/rights, review status, private/public, revision-tracked lifecycle | `test_contributions_storage.py` (9) |
| 4 | Documents | Complete | Allowlisted upload, signature checks, disk storage, SHA-256, local extraction, replace/retire/version | `test_documents_search.py` (6) |
| 5 | Search and discovery | Complete | Public-only corpus, exact keyword + TF-IDF similarity labels, filters, pagination, disclosed expansion | `test_documents_search.py`; `test_classification_comparison.py` |
| 6 | Classification | Complete | Transparent keyword evidence, confidence, supporting terms, heuristic disclaimer | `test_classification_comparison.py` (6) |
| 7 | Comparison | Complete | 2–5 records, shared terms, pairwise lexical similarity, non-equivalence disclaimer | `test_classification_comparison.py` |
| 8 | Revision history | Complete | Append-only metadata revisions, field diffs, actor/time, restore creates new revision | `test_revisions_assistant_profiles.py` (5) |
| 9 | Forks | Complete | Public published source → private draft fork, copies evidence/documents, attribution | `test_repositories_permissions.py` |
| 10 | Proposals and review | Complete | Proposal types, editor decisions, reviewer comments, notifications, no silent research mutation | `test_collaboration.py` (7) |
| 11 | Discussions/moderation | Complete | General/repository threads, questions, accepted answers, locking, reports, hide/restore | `test_collaboration.py` |
| 12 | Digital museum | Complete | Collections, objects, provenance/rights, primary images, additional media attachments | `test_museum_graph_analytics.py` (5) |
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

Recorded result before the final documentation commit:

```text
54 passed in 30.28s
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

`scripts/smoke_details.py` rendered repository, contribution, museum object, discussion,
organisation, researcher and settings detail views with no page errors after fixing a detached
SQLAlchemy relationship.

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
6. No full browser E2E suite, load testing or penetration testing.
7. SQLite is not a multi-server/high-concurrency database.
8. User research content is unverified by design; provenance and review labels are workflow aids.

## 7. Run and verify

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Open <http://localhost:8501> and follow first-run setup. For the full workflow see
[USER_GUIDE.md](USER_GUIDE.md); for the security boundary see [SECURITY.md](SECURITY.md); for test
scope see [TESTING.md](TESTING.md).
