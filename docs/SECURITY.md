# OMNILOGY Security and Privacy

## 1. Scope and honest status

OMNILOGY now has a **production deployment profile** (PostgreSQL, private
Supabase Storage, HTTPS, email verification, password reset, database-backed
limits, off-platform backups). That is not the same as a security certification.

- No independent penetration test, SOC 2 audit, ISO certification, load test or
  formal threat-model review has been performed.
- The free hosting/database/storage providers have no uptime SLA on their free
  plans.
- The application is a Streamlit app, not a hardened API gateway or multi-tenant
  hypervisor.
- Administrators can read private research and personal account data.
- User research is unverified by design; provenance controls are not truth
  verification.

Production must remain locked unless every configured dependency is real and
passing. Never put secrets in Git, screenshots, issues or documentation.

## 2. Deployment and transport

- Public production URL must be HTTPS. `OMNILOGY_PUBLIC_BASE_URL` must start
  with `https://`; the app refuses to start otherwise.
- Streamlit Community Cloud terminates TLS and serves the app over HTTPS.
- Community Cloud hosts apps in the United States and applies platform-wide
  configuration. Its documentation states that it disables XSRF protection and
  shows error details off; these are platform properties, not OMNILOGY
  settings. Do not assume custom reverse-proxy controls on the free tier.
- Secrets are injected through Streamlit Cloud's Secrets editor (flat uppercase
  keys), GitHub Actions secrets for the optional backup job, or an untracked
  local `.env` for development. `.env`, `.streamlit/secrets.toml` and `data/`
  are git-ignored.
- PostgreSQL connections use psycopg 3 with TLS (`sslmode=require` by default).
  Supabase Storage uses the S3-compatible API over HTTPS with path-style
  addressing and S3v4 signatures.
- The app refuses to start when the production profile lacks PostgreSQL,
  Supabase S3 endpoint/region/access keys/uploads bucket, a separate private
  backup bucket, HTTPS URL, SMTP or a 32+ character secret key. The first-run
  administrator additionally requires `OMNILOGY_SETUP_TOKEN`.
- Supabase Storage S3 access keys bypass row-level security and can access all
  buckets in the project. Store them only in server-side secrets; never use a
  `service_role` or `anon` JWT as the S3 credential and never expose these keys
  to a browser.

Residual platform risks: shared free-tier infrastructure, provider-side
incidents, US data location, platform log access, dependency compromise and
denial of service. The operator must monitor the provider status pages and the
application's system-health panel.

## 3. Accounts, passwords and sessions

- The first account is created only while the users table is empty and becomes
  the administrator. No default account or password exists.
- Production first-run setup requires the deployment setup token. Compare it
  with `secrets.compare_digest`; rotate or remove it from secrets after setup.
- Passwords are hashed with **bcrypt, cost 12**. Plain-text passwords are never
  stored or logged.
- Password policy: at least 12 characters, upper case, lower case, a number and
  a symbol; maximum 72 bytes for bcrypt.
- Sign-in accepts a username or email. Unknown users perform a dummy bcrypt
  check to reduce timing-based enumeration; failures return one generic
  message.
- Inactive accounts cannot sign in. Active sessions are invalidated on the next
  request when the account is deactivated or `session_version` changes.
- The Streamlit session stores only the user ID/username/role, session version
  and timestamps. The user row is re-read from the database on each request.
- Idle sessions expire after **480 minutes** by default.
- Password change requires the current password and confirmation; success
  increments `session_version` and signs out other sessions.
- Audit events are best-effort rows in `activity_logs` for setup, sign-in,
  registration, password changes, role/status changes, reset, deletion, demo
  operations and backups. Audit failure never blocks the user workflow.

### Email verification

When `OMNILOGY_REQUIRE_EMAIL_VERIFICATION=true` (production default), accounts
are created unverified and cannot sign in until the link is used. Tokens are
32-byte random values, stored only as SHA-256 hashes, single-use, expiring
(24 hours by default), invalidated when reissued and consumed under a database
row lock. Delivery uses SMTP with STARTTLS by default.

### Password reset

Reset tokens are random, hashed, single-use and expire after 60 minutes by
default. Requests are rate-limited per account (3/hour) and per IP when
available. Unknown addresses receive the same generic UI response and no email.
A successful reset marks the email verified, revokes outstanding tokens and
increments the session version. Weak new passwords are rejected before the
token is consumed.

### Abuse limits

`login_attempts` is a database table, not process memory:

- per-account login failures: 5 in 15 minutes, then a 15-minute lockout;
- per-IP login failures: 50 in 15 minutes when a client IP is exposed;
- password-reset requests: 3 per account/hour and 5 per IP/hour;
- verification resends: 3 per account/hour and 5 per IP/hour;
- registrations: 5 per IP/hour.

**Important limitation:** per-IP controls depend on a trustworthy proxy header
(`CF-Connecting-IP`, `X-Real-Ip` or `X-Forwarded-For`). Streamlit Community
Cloud's exposed headers have not been verified to include a client IP. When no
IP is available, only per-account/per-identity limits apply. Do not describe
this as complete network-level DDoS protection.

### Account deletion

Deletion requires the current password and typing `DELETE` exactly. It
anonymises the account row and profile, removes memberships, bookmarks,
notifications and tokens, deactivates the account and preserves authored
research with a stable pseudonymous attribution. The last active administrator
cannot delete their account. Backups made before deletion can still contain the
old personal data until they expire; this is documented in
[PRIVACY.md](PRIVACY.md).

## 4. Authorisation and private data

Authorisation is centralised in `core/permissions.py` and enforced again in
state-changing services; hiding a UI control is never the only control.

- Private/draft repositories are visible only to their owner, collaborators and
  administrators.
- Public discovery always requires `visibility == "Public" AND
  publication_status == "Published" AND is_deleted == False`.
- `list_repositories()` never returns private/draft records; owner views use a
  separate query.
- Private contributions and documents require repository edit access.
- Search and the assistant build their corpus from public, published,
  non-deleted repositories only. Tests assert private text does not leak.
- Knowledge-graph entities linked to non-public repositories are excluded from
  public listings.
- Repository deletion is soft and requires typing the exact title. Files are
  retained.
- Moderators can hide/restore comments and resolve reports; hidden content is
  retained.
- Administrators can view and manage private records as part of platform
  administration. This is a deliberate, documented power, not an isolation
  guarantee against the machine/provider administrator.

## 5. Input, output and uploads

- Server-side validation covers usernames, emails, passwords, titles,
  descriptions, coordinates, URLs, ORCID format, roles, statuses, tags and
  upload metadata.
- SQLAlchemy parameterises queries; no user input is concatenated into SQL.
- User-provided strings rendered inside custom HTML pass through
  `components.cards.esc()`.
- Streamlit Markdown does not enable raw HTML for user content by default.
- Route names are checked against an explicit whitelist.
- Unexpected exceptions show a generic message; details go only to the log.

File controls:

- Extension allowlist: PDF, DOCX, TXT, CSV, Markdown, PNG/JPEG/GIF/WebP/TIFF,
  MP4/WebM, GeoJSON, GLB/glTF.
- Declared MIME types must be compatible; magic-byte checks apply to PDF, DOCX,
  PNG, JPEG, MP4 and GLB.
- Per-file limit defaults to 50 MB; upload count and per-user storage limits are
  configurable.
- Stored names are random UUID-based keys; original names remain metadata.
- Keys are normalised and checked for traversal. The local backend additionally
  resolves paths and asserts containment under the upload root.
- SHA-256 digests are stored for integrity checks.
- Supabase Storage objects are written with `CacheControl: private, max-age=0`;
  no public bucket, public ACL or public object URL is created.
- The application checks the combined uploads-plus-backups usage against an
  800 MB ceiling before writing a new object. The provider free allowance is
  1 GB, so the application ceiling leaves headroom for metadata and temporary
  provider objects. Uploads are refused above the ceiling; research is never
  deleted to make room and billing is never upgraded automatically.
- Downloads and previews are served by Streamlit after service-level permission
  checks, not by a general-purpose web server.
- Failed extraction is recorded and displayed; no placeholder text is invented.

**Not implemented:** antivirus/malware scanning, content disarm and
reconstruction, OCR, client-side encryption, copyright verification,
cultural-heritage clearance or file provenance verification. Do not upload
malware or highly sensitive material.

## 6. Data at rest and backups

- Local mode: `data/` contains SQLite, uploads, extracted text, audit records
  and backups. It is not encrypted by OMNILOGY; protection depends on OS
  account security, disk encryption and physical access control.
- Production: metadata is in Neon PostgreSQL; uploads are in a private Supabase
  Storage bucket; backups are in a separate private Supabase Storage bucket.
  OMNILOGY does not add client-side encryption, so it relies on provider
  transport/storage controls and on keeping buckets private. Public bucket
  policies, public URLs, custom domains and public ACLs must remain disabled.
- Production backup archives contain a logical database dump (including
  password hashes, emails and private research) plus every managed file. They
  are highly sensitive. Keep the backup bucket private, rotate the Supabase S3
  access keys, and never attach an archive to a public issue.
- Streamlit Cloud's filesystem is ephemeral. Never treat a local file in the
  production container as durable; PostgreSQL and Supabase Storage are the
  sources of truth.
- Neon Free includes a 6-hour point-in-time restore window (up to 1 GB of
  changes) and one manual snapshot. Supabase/provider snapshots do not replace
  the application's logical backup because they do not cover both stores
  consistently.
- Supabase Storage Free caps a single uploaded object at 50 MB and total file
  storage at 1 GB. The application's 800 MB ceiling is a safety control, not a
  provider guarantee; keep backup archives below the per-file limit.

## 7. Monitoring and incident response

- `/settings` shows database latency/dialect/schema, object-storage health,
  uploads-plus-backups capacity and configuration issues to signed-in
  administrators.
- Streamlit Cloud logs and provider dashboards are the external monitoring
  surfaces. Free plans have limited retention; export relevant logs promptly.
- There is no paging/on-call integration, intrusion detection, WAF or central
  SIEM. Public deployment without at least provider alerts and a named operator
  is not recommended.

Suggested incident steps:

1. Preserve logs and record UTC time, affected accounts and data categories.
2. If credentials may be exposed, rotate the database password, Supabase S3
   access keys, SMTP key, setup token and `OMNILOGY_SECRET_KEY`; redeploy.
3. If account compromise is suspected, deactivate the account or change the
   password (which increments `session_version` and revokes sessions).
4. If the database is corrupted, stop writes, take a provider snapshot and
   restore the newest verified logical backup into an empty database.
5. Notify affected users and the relevant data-protection authority when the
   operator's legal obligations require it. This project does not provide legal
   advice.

## 8. Known security boundaries

1. Provider/administrator compromise defeats application controls.
2. Administrators can see private content and change roles.
3. No 2FA, SSO, WebAuthn or hardware-key support.
4. No antivirus, sandbox detonation, OCR or content disarm.
5. No client-side encryption or customer-managed keys.
6. Per-IP rate limits are unverified on Streamlit Community Cloud; per-account
   limits are the reliable control.
7. No independent penetration test, fuzzing campaign or load test.
8. Neon Free has no SLA and can suspend compute when quota is exhausted.
9. Free-tier email has a 300/day limit and shared-IP deliverability; a
   verification email can land in spam.
10. Logical backups are point-in-time exercises, not continuous replication.
    The free RPO depends on how often an operator runs a backup.
11. Content reports and audit logs can be altered by someone with direct
    database or filesystem access.
12. The lexical assistant/classification/comparison output can be wrong; it is
    not a security or factual authority.

## 9. Reporting a problem

This is a self-hosted project without a hosted security team. Preserve the
application log (local `data/logs/omnology.log` or Streamlit Cloud logs), record
reproduction steps, and avoid attaching private research, passwords, tokens or
backup archives. Fixes should include a regression test where practical.
