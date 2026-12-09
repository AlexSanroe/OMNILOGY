# OMNILOGY Security and Privacy

## Intended deployment

OMNILOGY is a **local-first, single-machine application**. The intended deployment is a trusted
Windows workstation accessed at `127.0.0.1`. It is not designed or hardened for direct exposure to
the public internet, multi-tenant hosting, or hostile administrators.

For local-only operation, bind explicitly to loopback:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

If you change the bind address, place OMNILOGY behind a hardened reverse proxy with TLS, access
control, rate limiting, backups and monitoring. That configuration is outside this build's scope.

## Accounts and sessions

- The first account is created only while the users table is empty. It becomes the administrator.
- No default account or password exists; no credential is hard-coded in source or docs.
- Passwords are hashed with **bcrypt, cost 12**. Plain-text passwords are never stored or logged.
- Password policy: at least 12 characters, upper case, lower case, a number and a symbol; maximum
  72 bytes for bcrypt.
- Sign-in accepts a username or email. Failures return one generic message.
- Inactive accounts cannot sign in and active sessions are invalidated on the next page load.
- The Streamlit session stores only the user ID/username/role and timestamps. The user row is
  re-read from the database on each request; role changes take effect immediately.
- Idle sessions expire after **480 minutes** by default (`OMNILOGY_SESSION_TIMEOUT_MINUTES`).
- Password changes require the current password and confirmation.
- Audit events are written to `activity_logs` for first-run setup, sign-in, registration, password
  changes, role/status changes, demo operations and backups. The audit writer is best-effort and
  never blocks the workflow.

**Not implemented:** email verification, password reset, two-factor authentication, account lockout,
login rate limiting, secure remote session storage or SSO.

## Authorization and private data

Authorization is centralized in `core/permissions.py` and enforced again in state-changing services;
hiding a UI control is never the only control.

- Private/draft repositories are visible only to their owner, collaborators and administrators.
- Public discovery always requires `visibility == "Public" AND publication_status == "Published"
  AND is_deleted == False`.
- `list_repositories()` intentionally never returns private/draft records; owner views use a separate
  query.
- Private contributions require repository edit access.
- Document access, replacement and retirement require repository edit access.
- Search and the assistant build their corpus from public, published, non-deleted repositories only.
  Tests assert that private text does not appear in results.
- Knowledge-graph entities linked to non-public repositories are excluded from public listings.
- Repository deletion is soft and requires typing the exact title. Files are retained.
- Administrators can view and manage private records as part of platform administration. This is a
  deliberate, documented power, not an isolation guarantee against the machine administrator.

## Input and output handling

- Server-side validation covers usernames, emails, passwords, titles, descriptions, coordinates,
  URLs, ORCID format, roles, statuses, tags and upload metadata.
- SQLAlchemy parameterizes queries; no user input is concatenated into SQL.
- User-provided strings rendered inside custom HTML pass through `components.cards.esc()`.
- Streamlit Markdown does not enable raw HTML for user content by default.
- Route names are checked against an explicit whitelist.
- Unexpected exceptions show a generic message; details go only to the local log.

## File upload controls

- Extension allowlist: PDF, DOCX, TXT, CSV, Markdown, PNG/JPEG/GIF/WebP/TIFF, MP4/WebM, GeoJSON,
  GLB/glTF.
- Declared MIME types must be compatible; simple magic-byte checks apply to PDF, DOCX, PNG, JPEG,
  MP4 and GLB.
- Per-file limit defaults to **50 MB**; the UI also limits how many files one form accepts.
- Stored names are random UUIDs, with original names kept only as metadata.
- Paths are resolved and checked against the upload root to block traversal.
- SHA-256 digests are stored for integrity checks.
- Files are served through Streamlit image/download widgets, not executed or served by a general web
  server. There is no script execution endpoint.
- Failed extraction is recorded and displayed; no placeholder text is invented.

**Not implemented:** antivirus/malware scanning, content disarm and reconstruction, OCR, encryption at
rest, copyright verification, cultural-heritage clearance or file provenance verification.

## Content integrity and moderation

- Contributions start as **Unverified**. Review status can be changed only by repository editors.
- Revisions are append-only; restoring old metadata creates a new revision.
- Accepting a proposal records the decision but does not silently rewrite the research record.
- Discussions support reports. Moderators can hide/restore comments and resolve/dismiss reports;
  hidden comments are retained in the database.
- Analytics distinguishes real from demonstration records in public views.
- Demo records are labelled and removal targets only demo-flagged rows/accounts/files.

These are provenance and moderation aids. They do not verify scientific claims, citations, identity,
ownership or legal rights.

## Data at rest and backups

`data/` contains the SQLite database, uploads, extraction text, audit records and backups. It is
**not encrypted** by OMNILOGY. Protection depends on Windows account security, disk encryption
(BitLocker or similar), physical access control and safe backup handling.

Backups are ZIP files containing a consistent SQLite copy, managed uploads and restore instructions.
They may contain private research, personal data and password hashes. Store and transfer them
accordingly; the application does not upload them anywhere.

## Resource limits and denial-of-service posture

- Upload size/count limits, capped search corpus, capped document text and a bounded assistant
  retrieval set reduce accidental resource exhaustion.
- SQLite uses WAL and a busy timeout for local concurrency.
- There is no internet-facing rate limiter, request queue, worker isolation or multi-tenant quota.
- A malicious local authenticated user can still consume disk space within configured limits or
  create many records.

## Known security boundaries

1. Local machine compromise defeats application controls.
2. Administrators can see private content and change roles.
3. No email verification means account emails are self-asserted.
4. No password reset means a lost administrator password requires offline database recovery.
5. No antivirus or sandboxing for uploaded documents.
6. No encryption at rest or encrypted backups.
7. No 2FA, login throttling or account lockout.
8. Lexical search/classification/assistant output can be wrong; it is not a security or factual
   authority.
9. Streamlit supplies the web/session layer. This build does not add a separate API gateway, custom
   TLS or hardened production deployment.
10. Content reports and audit logs are local and can be altered by someone with direct database or
    filesystem access.

## Reporting a problem

This is a local project without a hosted security team. Preserve the local log
(`data/logs/omnology.log`), record reproduction steps, and avoid attaching private research or
passwords. Fixes should include a regression test where practical.
