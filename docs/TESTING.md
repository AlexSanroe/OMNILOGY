# OMNILOGY Testing

## Commands

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe -m pytest -q
```

The last recorded full run on 2026-12-09 was **58 passed**. Tests use a temporary data directory set
by `tests/conftest.py`, drop/recreate the schema before each test and clear managed uploads.

Static validation used during the build:

```powershell
.\.venv\Scripts\python.exe -m compileall -q app.py components views services core database config tests
.\.venv\Scripts\ruff.exe check app.py components views services core database config tests --select F,E9
```

Optional manual UI smoke scripts (each uses its own temporary data directory):

```powershell
.\.venv\Scripts\python.exe scripts\smoke_flows.py
.\.venv\Scripts\python.exe scripts\smoke_details.py
.\.venv\Scripts\python.exe scripts\smoke_services.py
.\.venv\Scripts\python.exe scripts\e2e_ui_probe.py
```

`smoke_flows.py` performs first-run administrator creation with demo data and visits every top-level
route through Streamlit's `AppTest`. `smoke_details.py` exercises detail pages for a repository,
contribution, museum object, discussion, organisation, researcher and settings. `e2e_ui_probe.py`
drives 65 end-to-end checks through widgets and reads the database back to confirm persistence.
These are manual diagnostics, not part of the pytest count.

## Test groups (58 tests)

| File | Tests | Focus |
|------|-------|-------|
| `test_authentication.py` | 6 | First-run lockout, bcrypt hashes, sign-in identities, duplicate/weak registration, password change (including detached user) |
| `test_repositories_permissions.py` | 10 | Private isolation, publish rules, collaborator access, bookmarks, soft deletion, forks, zero coordinates, administration |
| `test_documents_search.py` | 6 | Extraction, search indexing, private exclusion, replacement, retirement, permission, unsupported types |
| `test_classification_comparison.py` | 6 | Keyword classification, insufficient evidence, document-assisted classification, similarity limits, input bounds, private access |
| `test_collaboration.py` | 8 | Proposal decisions, self-review block, accepted answers, comment locks/locking permissions, reports, moderation |
| `test_museum_graph_analytics.py` | 6 | Object image/media, object edit validation, entity relationships, private graph filtering, real/demo analytics |
| `test_demo_data.py` | 2 | Demo labels/idempotence and removal preserving real records |
| `test_revisions_assistant_profiles.py` | 5 | Append-only revisions/restore, assistant public-only retrieval, organisations, profiles/statistics, validation |
| `test_contributions_storage.py` | 9 | Contribution lifecycle/visibility, tag reuse, path/file validation, notifications, backup archive |

## What is covered

- **Security basics:** bcrypt verification, generic authentication failure, inactive accounts,
  permission checks in services, private repository/contribution/document isolation, assistant and
  search exclusion of private text, path traversal rejection, extension/magic-byte/size validation.
- **Data integrity:** document hashing and byte round-trip, extraction, replacement/retirement,
  revision append/restore, fork attribution, contribution deletion blocked while documents are linked,
  soft repository deletion, demo removal preserving genuine rows.
- **Research behaviour:** public/published discovery rules, exact vs lexical search labels, keyword
  classification confidence, comparison bounds/disclaimer, analytics real/demo split, graph
  visibility.
- **Collaboration:** proposal workflow does not mutate research, self-review blocked, accepted
  answers, locked threads, reports/moderation, notifications per user.
- **Storage:** managed upload names, backup ZIP contains a database copy and manifest.
- **Presentation and workflow smoke:** separate `AppTest` scripts confirm first-run, top-level and
  detail route rendering, and a 65-check widget-driven end-to-end probe confirms persistence across
  the core workflows; these are not counted as pytest tests.

## What is not covered

- Real-browser cross-browser automation, visual regression, accessibility certification or
  click-by-click coverage of every conceivable UI state. The E2E probe uses Streamlit's AppTest
  harness rather than a real browser; a live browser check of the first-run page was manual.
- Load, concurrency, fuzzing, penetration testing or malware scanning.
- OCR for scanned PDFs; no OCR is implemented.
- External email, cloud AI, Docker, PostgreSQL or multi-server deployment.
- Scientific correctness of user-supplied research or citation verification.
- Windows filesystem edge cases beyond the tested managed-path checks.
- Real-time collaboration and multi-writer SQLite contention under production load.

A passing suite means the implemented behaviours above were exercised in an isolated local
environment. It is not a claim of production security certification or factual verification of
research content.
