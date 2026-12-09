# OMNILOGY Production Deployment

This is the zero-budget reference deployment:

- **Streamlit Community Cloud** — public app hosting
- **Neon Free** — PostgreSQL
- **Supabase Storage Free** — private uploads and private backups over its S3-compatible API
- **Brevo Free** — SMTP verification and password-reset email
- **GitHub** — source, CI and optional scheduled backup

**No public OMNILOGY deployment exists yet.** This document is the verified
configuration runbook, not evidence that the app is already online. The app
intentionally refuses to start in production until real credentials are present
and every readiness check passes.

See [PROVIDER_EVALUATION.md](PROVIDER_EVALUATION.md) for the free-tier facts and
their sources, and [SECURITY.md](SECURITY.md) before exposing real user data.

## 0. Prerequisites

1. A GitHub account with admin rights to the OMNILOGY repository.
2. A Streamlit Community Cloud account connected to GitHub.
3. A Neon account. The Free plan needs no payment method.
4. A Supabase account with a Free project. The Free plan needs no payment
   method. Create the project in a region appropriate for the operator and
   users; record the region in the privacy notice. The S3 protocol and its
   access keys are configured in the Storage settings. Do not enter a paid plan
   without explicit approval.
5. A Brevo account with a verified sender (and ideally an authenticated domain).
6. A password manager and an offline place for the setup token and recovery
   codes.
7. This repository passing locally:

   ```powershell
   $env:PYTHONIOENCODING = "utf-8"
   .\.venv\Scripts\python.exe -m pytest -q
   ```

Do not proceed if the suite fails. Do not commit `.env`,
`.streamlit/secrets.toml`, database URLs, API keys or backup archives.

## 1. Create the Neon PostgreSQL database

1. Create a project in a region appropriate for the operator and users. The app
   itself is hosted in the United States on Community Cloud; choose deliberately
   and record the region in the privacy notice.
2. Use the **pooled** connection string where available. It is designed for
   serverless/short-lived clients and suits Streamlit better than a direct
   connection.
3. Copy the connection string. It looks like:

   ```text
   postgresql://USER:PASSWORD@ep-xxxx-pooler.REGION.aws.neon.tech/DBNAME?sslmode=require
   ```

   OMNILOGY accepts `postgresql://`, `postgres://` or
   `postgresql+psycopg://` and normalises it to psycopg 3.
4. Keep the password out of chat, screenshots and Git.
5. Do not run migrations manually for a first deployment; the app runs Alembic
   under a transaction-scoped advisory lock on first start.

Free-plan facts to plan around: 1 GB PostgreSQL storage per project, 100
CU-hours per project/month, 5 GB public network transfer per project/month,
scale-to-zero after 5 minutes, a 6-hour restore window (up to 1 GB of changes)
and one manual snapshot. A suspended project must be upgraded or wait for the
next billing period; OMNILOGY cannot bypass that.

## 2. Create the private Supabase Storage buckets

Create a Supabase project and keep the database unused by OMNILOGY (the app
continues to use Neon for PostgreSQL). Create **two private buckets**, for
example:

- `omnology-uploads` — research files, avatars, museum media;
- `omnology-backups` — logical backup ZIPs.

Requirements:

- Keep both buckets **private**. Do not create public bucket policies, public
  URLs or a public custom domain for either bucket.
- In **Storage → S3 Configuration**, enable the S3 protocol and generate a pair
  of **S3 access keys**. Copy the endpoint and region shown on that page.
- Use the Storage S3 access keys, **not** the project `service_role` or `anon`
  JWT keys. S3 access keys bypass row-level security and must stay server-side
  only; never put them in client code, screenshots, logs, chat or Git.
- The Supabase S3 endpoint is normally:

  ```text
  https://<PROJECT_REF>.storage.supabase.co/storage/v1/s3
  ```

  The older `https://<PROJECT_REF>.supabase.co/storage/v1/s3` form also works,
  but the storage-specific hostname is preferred for uploads. Use the exact
  region shown in the dashboard.
- Set a bucket-level file-size limit at or below the Free plan's **50 MB
  per-file** limit. OMNILOGY's own per-file upload limit defaults to 50 MB, but
  a complete backup archive can exceed 50 MB; keep archives below the provider
  limit or use a larger paid plan only with explicit approval.
- Configure a lifecycle/retention rule or manual deletion routine for the backup
  bucket. The application trims local copies but does not silently delete
  remote backups.
- Optional but recommended: enable provider-side object versioning where the
  plan supports it. Supabase's S3 protocol does not implement S3 versioning
  semantics, so versioning must be configured through the provider controls.

The app uses **path-style** S3 addressing and the S3v4 signature, writes
`CacheControl: private, max-age=0`, and never creates a public ACL or public
URL. Downloads are proxied through permission-checked Streamlit code.

Supabase Storage Free includes **1 GB of file storage**, a **50 MB maximum file
size** and **5 GB egress** (plus 5 GB cached egress). To stay well inside the
free allowance, OMNILOGY enforces an **800 MB application ceiling** across both
buckets (`OMNILOGY_STORAGE_QUOTA_MB=800`). At 80% the administrator sees a
warning; when the next upload would exceed 800 MB, the upload is refused. The
app never deletes research to make room and never upgrades billing
automatically.

## 3. Configure Brevo SMTP

1. Create a Brevo account.
2. Verify a sender address and, for reliable production mail, authenticate the
   sending domain (SPF/DKIM records).
3. In **SMTP & API → SMTP**, generate an SMTP key.
4. Use:

   ```text
   Host: smtp-relay.brevo.com
   Port: 587
   STARTTLS: true
   Username: your Brevo login
   Password: the SMTP key
   Sender: the verified sender address
   ```

5. Send a test verification and reset email to a real mailbox before launch.
   Check spam and the Brevo transactional log.

Free-plan limit: **300 email sends/day**. Transactional mail beyond the limit
enters a retry queue of up to 1,000; beyond that it is not delivered. A public
registration burst can therefore exhaust email delivery for the day. See
[PROVIDER_EVALUATION.md](PROVIDER_EVALUATION.md).

## 4. Generate deployment secrets

Run locally and store the output in a password manager:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print('SECRET_KEY=' + secrets.token_urlsafe(48)); print('SETUP_TOKEN=' + secrets.token_urlsafe(32))"
```

- `OMNILOGY_SECRET_KEY` must be at least 32 random characters.
- `OMNILOGY_SETUP_TOKEN` gates first-run administrator creation. It is not a
  user password and is not stored in the database.
- Keep the setup token offline too: it may be needed if a disaster-recovery
  restore produces an empty database.

## 5. Push the repository to GitHub

The Streamlit app must be deployable from a GitHub repository branch. The
repository root is the project root; the entrypoint is `app.py`.

Before pushing, confirm the working tree contains no runtime data or secrets:

```powershell
git status --short
git grep -n -I -E "postgresql://|storage\.supabase\.co|SMTP_PASSWORD|SECRET_KEY=" -- ':!*.example' ':!docs/*'
```

The ignore rules cover `.env`, `.streamlit/secrets.toml`, `data/**`,
`*.zip` and `*.log`. Add a CI run before the first public launch:

- `.github/workflows/ci.yml` runs the full suite against a real PostgreSQL 16
  service and runs Ruff/compile checks.
- It uses no production credentials.

## 6. Deploy on Streamlit Community Cloud

1. Sign in at <https://share.streamlit.io>.
2. **Create app** → choose the GitHub repository and branch (`main`) → entrypoint
   `app.py`.
3. Select a supported Python 3.11 runtime.
4. Open **Advanced settings → Secrets** and paste the TOML below, replacing
   every placeholder. All keys are flat and uppercase because OMNILOGY bridges
   Streamlit secrets into environment variables.

```toml
OMNILOGY_ENV = "production"

OMNILOGY_DATABASE_URL = "postgresql://USER:PASSWORD@ep-xxxx-pooler.REGION.aws.neon.tech/DBNAME?sslmode=require"
OMNILOGY_DATABASE_SSL = "require"
OMNILOGY_DB_POOL_SIZE = "5"
OMNILOGY_DB_MAX_OVERFLOW = "5"

OMNILOGY_PUBLIC_BASE_URL = "https://YOUR-APP.streamlit.app"
OMNILOGY_SECRET_KEY = "REPLACE_WITH_48_RANDOM_CHARACTERS"
OMNILOGY_SETUP_TOKEN = "REPLACE_WITH_A_ONE_OFF_SETUP_TOKEN"

OMNILOGY_STORAGE_BACKEND = "s3"
OMNILOGY_S3_ENDPOINT_URL = "https://YOUR_PROJECT_REF.storage.supabase.co/storage/v1/s3"
OMNILOGY_S3_REGION = "YOUR_SUPABASE_PROJECT_REGION"
OMNILOGY_S3_ACCESS_KEY_ID = "REPLACE_WITH_SUPABASE_S3_ACCESS_KEY_ID"
OMNILOGY_S3_SECRET_ACCESS_KEY = "REPLACE_WITH_SUPABASE_S3_SECRET_ACCESS_KEY"
OMNILOGY_S3_UPLOAD_BUCKET = "omnology-uploads"
OMNILOGY_BACKUP_S3_BUCKET = "omnology-backups"
OMNILOGY_STORAGE_QUOTA_MB = "800"
OMNILOGY_STORAGE_WARNING_PERCENT = "80"

OMNILOGY_EMAIL_TRANSPORT = "smtp"
OMNILOGY_REQUIRE_EMAIL_VERIFICATION = "true"
OMNILOGY_SMTP_HOST = "smtp-relay.brevo.com"
OMNILOGY_SMTP_PORT = "587"
OMNILOGY_SMTP_USERNAME = "REPLACE_WITH_BREVO_LOGIN"
OMNILOGY_SMTP_PASSWORD = "REPLACE_WITH_BREVO_SMTP_KEY"
OMNILOGY_SMTP_SENDER = "REPLACE_WITH_VERIFIED_SENDER"
OMNILOGY_SMTP_SENDER_NAME = "OMNILOGY"
OMNILOGY_SMTP_STARTTLS = "true"

OMNILOGY_ALLOW_SELF_REGISTRATION = "true"
OMNILOGY_SESSION_TIMEOUT_MINUTES = "480"
OMNILOGY_MAX_UPLOAD_MB = "50"
OMNILOGY_MAX_FILES_PER_UPLOAD = "8"
OMNILOGY_BACKUP_RETENTION = "5"
OMNILOGY_MAX_EXPORT_MB = "512"
```

5. Deploy. Watch **Manage app → Cloud logs** for:
   - `OMNILOGY database ready: dialect=postgresql`
   - Alembic migration completion
   - no secret values in logs
6. If the page says **“This deployment is not fully configured for production
   and is intentionally locked”**, fix every listed item in Secrets and reboot
   the app. This is the expected fail-closed behaviour.

## 7. First-run administrator

1. Visit the public HTTPS URL. With an empty users table, the secure setup page
   appears.
2. Enter the setup token, administrator username, email, display name and a
   strong password (12+ characters, upper/lower/number/symbol).
3. The first administrator is created verified, because first-run setup itself
   was gated by the deployment token.
4. Sign out and back in to confirm the session works.
5. Remove `OMNILOGY_SETUP_TOKEN` from the Streamlit secrets after setup (keep
   the offline copy). This does not affect normal users; it prevents a future
   empty-database page from being used without the token. Reboot/redeploy to
   apply the secret change.
6. Do not create a default/shared account. Do not publish the setup token.

## 8. Verification after deployment

Perform all of these before announcing the URL:

- [ ] Production readiness panel shows no configuration issues.
- [ ] System health shows PostgreSQL online and the expected latency/schema.
- [ ] Object storage health shows `s3`.
- [ ] The Settings capacity panel reports uploads plus backups against the 800 MB ceiling.
- [ ] Register a normal test account; it cannot sign in before verification.
- [ ] The verification email arrives (check spam), the link works once, and the
      second use is rejected.
- [ ] Request a password reset; the link works once and revokes the old session.
- [ ] Upload a text/PDF document; download it; confirm SHA-256 in the document
      record and that the object is not publicly reachable.
- [ ] Create a backup from Settings; confirm it exists in the private backup
      bucket and download a copy over HTTPS.
- [ ] Restore that backup into a separate empty Neon database (or the local
      PostgreSQL test runner) and verify a document byte-for-byte.
- [ ] Sign in as two different users; confirm private research is isolated.
- [ ] Confirm the footer says global/private object storage, not local files.
- [ ] Confirm Cloud logs contain no passwords, tokens or connection strings.
- [ ] Run the CI workflow and record the result.
- [ ] Fill in [PRIVACY.md](PRIVACY.md) and publish the contact/controller.
- [ ] Confirm free-tier spend is $0 and no paid plan was enabled.

Record the UTC time, commit SHA, app URL, test accounts (not passwords) and
results. Do not call the app publicly available until these checks pass on the
real deployment.

## 9. Backups

See [BACKUP_RECOVERY.md](BACKUP_RECOVERY.md). The minimum launch policy:

- create a logical backup before every deployment and at least weekly;
- keep the backup bucket private with a retention/lifecycle rule;
- test a restore into a separate empty database before launch and quarterly;
- keep the setup token and provider recovery codes offline;
- remember that Neon Free's own restore window is only 6 hours.

The optional GitHub Actions workflow `.github/workflows/backup.yml` runs the
same backup code outside Streamlit. Configure repository secrets
`OMNILOGY_DATABASE_URL`, `OMNILOGY_S3_ENDPOINT_URL`, `OMNILOGY_S3_REGION`,
`OMNILOGY_S3_ACCESS_KEY_ID`, `OMNILOGY_S3_SECRET_ACCESS_KEY`,
`OMNILOGY_S3_UPLOAD_BUCKET`, `OMNILOGY_BACKUP_S3_BUCKET`,
`OMNILOGY_SECRET_KEY`, `OMNILOGY_PUBLIC_BASE_URL`, `OMNILOGY_SMTP_HOST`,
`OMNILOGY_SMTP_USERNAME`, `OMNILOGY_SMTP_PASSWORD`, `OMNILOGY_SMTP_SENDER` and
`OMNILOGY_SETUP_TOKEN`; run it manually first. Only add a `schedule:` after the
manual run is verified.

## 10. Updating and rolling back

1. Take and verify a backup.
2. Push a tested commit; Community Cloud redeploys automatically.
3. Watch Cloud logs and the system-health panel.
4. If the new version fails, redeploy the previous known-good commit in
   Community Cloud. Alembic migrations are forward-only; if a migration already
   changed the schema, restore the pre-deploy backup instead of assuming a code
   rollback reverts the database.
5. Re-run the verification checklist after a significant change.

## 11. Troubleshooting

| Symptom | Likely cause / action |
|---------|------------------------|
| App locked on startup | One or more production secrets missing/invalid; read the listed items and reboot |
| “Research database is temporarily unavailable” | Neon project suspended/quota exhausted, bad pooled URL, or TLS mode; check Neon console and logs |
| First request is slow | Neon Free scale-to-zero cold start |
| No verification email | Brevo sender/domain not verified, SMTP key wrong, daily 300 limit reached, or spam filtering |
| Supabase Storage health fails | Wrong S3 endpoint/region, revoked S3 access keys, bucket not private/exists, path-style request blocked, or the project is paused/over quota |
| Upload refused by storage ceiling | The 800 MB application ceiling includes private backups; remove disposable backup objects under the retention policy or lower usage. Do not upgrade billing without approval |
| Backup fails with provider file-size limit | Supabase Storage Free caps a single file at 50 MB; the logical archive is too large. Free space, keep archives below 50 MB, or obtain approval for a paid plan |
| Backup fails with export limit | Archive exceeds `OMNILOGY_MAX_EXPORT_MB`; reduce files or use provider snapshots plus a larger limit |
| “Oh no” / app restarts | Community Cloud resource limit (approx. 2.7 GB memory); reduce upload/search/export sizes and reboot |
| Sleeping app page | Community Cloud hibernates after 12 hours without traffic; any viewer can wake it |
| Restore says database is not empty | Restore requires a fresh empty database; do not force `--allow-nonempty` unless it is a verified disaster-recovery decision |

## 12. Cost control

The reference stack is $0/month only while every provider's free limits hold.
Before launch:

- disable paid upgrades and spending where the provider allows it;
- set Neon usage alerts where available (paid-plan feature; monitor manually on
  Free);
- watch Supabase Storage file storage/egress and the Neon compute/storage graphs;
- keep uploads, backups and exports bounded; the application ceiling is 800 MB
  across the uploads and backup buckets;
- verify the project is not paused for inactivity before relying on the backup
  workflow;
- do not add paid services without explicit operator approval.

Free-tier facts and current sources are recorded in
[PROVIDER_EVALUATION.md](PROVIDER_EVALUATION.md). Provider terms can change;
re-check before launch and at each renewal.
