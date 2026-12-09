# OMNILOGY Testing

## 1. Commands and recorded results

All timings below were recorded on 2026-12-10 on Windows 11 with Python 3.11.9.

### Local suite (SQLite)

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe -m pytest -q
```

Recorded result:

```text
83 passed, 3 skipped in 45.17s
```

The 3 skips are PostgreSQL-only concurrency tests. They are skipped on SQLite
by design, not failures.

### Full suite against real PostgreSQL 16

```powershell
.\.venv\Scripts\python.exe scripts\run_postgres_suite.py
```

The runner starts a temporary bundled PostgreSQL server (`pgserver`), points
`OMNILOGY_DATABASE_URL` at it, uses an isolated `OMNILOGY_DATA_DIR`, runs the
whole pytest suite, then removes the server.

Recorded result:

```text
86 passed in 153.47s (0:02:33)
```

This includes Alembic creation of the production schema, auth/token/rate-limit
tests, S3-compatible adapter and storage-ceiling tests, the logical backup
tests, multi-user isolation and the three concurrency tests. The run completes
without warnings; the earlier Alembic `path_separator` deprecation notice was
fixed.

### PostgreSQL backup + restore drill

```powershell
.\.venv\Scripts\python.exe scripts\verify_backup_restore.py
```

Recorded result (abridged):

```text
SOURCE: {"users": 1, "repositories": 1, "documents": 1}
RESTORE CLI: Restore complete. (11 rows, 1 file, 32 application tables)
VERIFY: document_text "Excavation layer II: carbonised grain sample 47."
        document_sha256 aa7b17678768e0e9bd0acd68033593b3c2ff45b6a4719ef9c768a36ca4c89ece
NONEMPTY_PROTECTION: refused
BACKUP_RESTORE_OK
```

This creates a source database, archives logical rows plus a managed upload,
restores through `scripts/restore_backup.py` into a **separate empty database**,
verifies file bytes/hash and confirms a second restore is refused because the
target is non-empty.

### UI-driven end-to-end probe

```powershell
.\.venv\Scripts\python.exe scripts\e2e_ui_probe.py
```

Recorded result:

```text
E2E UI CHECKS PASSED: 65
```

The probe drives an isolated temporary installation through Streamlit widgets
and reads the database back only to confirm persistence. It covers first-run
setup, sign-in/password change, repositories, contributions, documents,
revisions, forks, search, comparison, assistant, museum, graph, organisations,
profiles, registration, proposals, notifications, discussions, moderation,
collaborators, user administration, backup, demo lifecycle and visitor
isolation.

### Static checks

```powershell
.\.venv\Scripts\python.exe -m compileall -q app.py components views services core database config tests scripts
.\.venv\Scripts\ruff.exe check app.py components views services core database config tests scripts --select E9,F
```

Recorded result: compileall passes; Ruff `E9,F` passes.

A broader default Ruff run reports pre-existing style warnings; `E9,F` is the
meaningful correctness gate used for this build.

### Optional manual smoke scripts

Each uses its own temporary data directory:

```powershell
.\.venv\Scripts\python.exe scripts\smoke_flows.py
.\.venv\Scripts\python.exe scripts\smoke_details.py
.\.venv\Scripts\python.exe scripts\smoke_services.py
```

These are diagnostics, not part of the pytest count.

### CI workflow

`.github/workflows/ci.yml` runs the suite against a PostgreSQL 16 service
container and runs compile/Ruff checks. It is committed configuration; it has
**not** been executed on GitHub because this repository has no remote yet and
no public deployment exists. Do not cite a green CI badge until it actually
runs.

## 2. Test groups (86 total)

| File | Tests | Focus |
|------|-------|-------|
| `test_auth_production.py` | 10 | Required verification, single-use/expiry, password reset and session revocation, reset-token preservation on rejected passwords, generic unknown-account responses, reset limits, login lockout, registration limits, account anonymisation/research retention, last-admin protection |
| `test_authentication.py` | 6 | First-run lockout, bcrypt hashes, sign-in identities, duplicate/weak registration, password change (including detached user) |
| `test_repositories_permissions.py` | 10 | Private isolation, publish rules, collaborator access, bookmarks, soft deletion, forks, zero coordinates, administration |
| `test_documents_search.py` | 6 | Extraction, search indexing, private exclusion, replacement, retirement, permission, unsupported types |
| `test_classification_comparison.py` | 6 | Keyword classification, insufficient evidence, document-assisted classification, similarity limits, input bounds, private access |
| `test_collaboration.py` | 8 | Proposal decisions, self-review block, accepted answers, comment locks/locking permissions, reports, moderation |
| `test_museum_graph_analytics.py` | 6 | Object image/media, object edit validation, entity relationships, private graph filtering, real/demo analytics |
| `test_demo_data.py` | 2 | Demo labels/idempotence and removal preserving real records |
| `test_revisions_assistant_profiles.py` | 5 | Append-only revisions/restore, assistant public-only retrieval, organisations, profiles/statistics, validation |
| `test_contributions_storage.py` | 9 | Contribution lifecycle/visibility, tag reuse, path/file validation, notifications, local backup archive |
| `test_s3_storage.py` | 7 | Real S3-compatible round trip via `moto`: private keys/ACL, local temp copy, copy/delete, health probe, path-style/checksum client configuration, document upload/download, traversal and size limits, combined uploads-plus-backups 800 MB ceiling rejection preserving existing research, and backup-bucket-only upload |
| `test_production_backup.py` | 2 | Production JSONL + managed-files archive and manifest; mismatched backup table sets are refused |
| `test_production_config.py` | 6 | Complete Supabase production configuration passes, local defaults fail closed, incomplete S3/SMTP/secret/HTTPS/backup settings are rejected, plaintext database TLS and missing STARTTLS are refused, HTTPS/separation/quota rules are enforced, service-role JWT keys are rejected as S3 credentials |
| `test_concurrency.py` | 3 | PostgreSQL-only parallel registration, single-use token race and concurrent login-failure counting |

## 3. What is covered

- **Authentication:** bcrypt verification, generic authentication failure,
  inactive accounts, required email verification, single-use/expiring
  verification and reset tokens, password-reset session revocation, login
  lockout, registration limits, account deletion/anonymisation, last-admin
  protection.
- **Security basics:** permission checks in services, private
  repository/contribution/document isolation, assistant and search exclusion of
  private text, path traversal rejection, extension/magic-byte/size validation,
  private S3 keys/ACL behavior, and refusal of writes that would exceed the
  combined uploads-plus-backups application ceiling.
- **Data integrity:** document hashing and byte round-trip, extraction,
  replacement/retirement, revision append/restore, fork attribution,
  contribution deletion blocked while documents are linked, soft repository
  deletion, demo removal preserving genuine rows, logical backup/restore with
  matching bytes.
- **PostgreSQL concurrency:** parallel account creation, exactly one successful
  use of a verification token, concurrent failed-login counting.
- **Research behaviour:** public/published discovery rules, exact vs lexical
  search labels, keyword classification confidence, comparison
  bounds/disclaimer, analytics real/demo split, graph visibility.
- **Collaboration:** proposal workflow does not mutate research, self-review
  blocked, accepted answers, locked threads, reports/moderation, notifications
  per user.
- **Storage:** managed upload names, local and S3-compatible storage, backup
  manifest and restore safety.
- **Presentation/workflow smoke:** AppTest scripts confirm first-run,
  top-level/detail route rendering, and the 65-check widget-driven E2E probe
  confirms persistence across core workflows.

## 4. What is not covered

- A real Streamlit Community Cloud deployment, real Neon project, live
  Supabase Storage project or real Brevo delivery. Those require operator
  credentials and are explicitly **not claimed** as tested.
- GitHub Actions execution of the provided CI/backup workflows.
- Real-browser cross-browser automation, visual regression, accessibility
  certification or click-by-click coverage of every UI state. The E2E probe
  uses Streamlit's AppTest harness.
- Load, stress, fuzzing, penetration testing, malware scanning or DDoS testing.
- OCR for scanned PDFs.
- Client-side encryption, key management or backup archive encryption.
- Scientific correctness of user research, citation verification, ethics
  review or copyright clearance.
- Multi-region failover, provider outage behavior, Neon quota exhaustion,
  Community Cloud hibernation, real Supabase lifecycle/versioning behavior, or
  the provider's 50 MB per-object rejection against a live project.
- Per-IP rate limiting on Community Cloud, because its exposed client-IP
  headers are unverified.
- Windows filesystem edge cases beyond the tested managed-path checks.
- Real-time collaboration or multi-writer contention under production load.

## 5. Interpretation

A passing suite means the implemented behaviours were exercised in an isolated
environment, including a real PostgreSQL engine and a real S3-compatible
server. It is not a production security certification, an uptime measurement or
factual verification of research content. The public app remains undeployed
until real provider credentials and the deployment checklist in
[DEPLOYMENT.md](DEPLOYMENT.md) are completed.
