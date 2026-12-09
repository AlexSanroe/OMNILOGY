# OMNILOGY Backup and Recovery

## 1. What must be protected

| Store | Contents | Native protection on the free stack | OMNILOGY backup |
|-------|----------|-------------------------------------|-----------------|
| Neon PostgreSQL | users, profiles, repositories, contributions, revisions, discussions, audit, tokens | 6-hour point-in-time history (up to 1 GB of changes), 1 manual snapshot | Logical JSONL dump inside every production archive |
| Supabase Storage uploads | documents, images, avatars, museum media | Provider durability/versioning if enabled | Every managed object copied into the archive |
| Supabase Storage backups | production archives | Private bucket; add lifecycle to control storage usage | Restore source |
| Streamlit Cloud filesystem | temporary local copies/logs | **Ephemeral** | Never treated as durable |

The application archive is deliberately portable and covers both stores
consistently enough to rebuild an OMNILOGY instance without Neon- or
Supabase-specific tooling.

## 2. Recovery objectives

Suggested policy (the operator must approve the real values):

| Objective | Free-stack reality |
|-----------|--------------------|
| RPO (maximum lost writes) | 6 hours with Neon PITR; longer if relying only on manual logical backups (for example 24 hours with daily backups, 7 days with weekly) |
| RTO (time to restore service) | Minutes to a few hours: create an empty Neon database and Supabase Storage bucket, run the restore CLI, verify, then point Streamlit secrets at the restored stores |
| Backup retention | Local default 5 archives; choose a private backup-bucket lifecycle (for example 30 or 90 days) |
| Restore testing | Before launch, after material changes, and quarterly |

There is no automatic failover, cross-region replication or zero-data-loss
guarantee on the free plans. Streamlit Community Cloud can hibernate or have an
outage; the durable data remains in Neon and Supabase Storage.

## 3. Creating a backup

### From the application

Sign in as an administrator → **Settings → Backup → Create backup now**.

Production mode writes:

```text
omnology_backup_YYYYMMDD_HHMMSS.zip
├─ database/rows.jsonl       # every application table, type-tagged JSON lines
├─ database/manifest.json    # format, UTC time, row/file counts, dialect
├─ uploads/…                 # every managed object
└─ BACKUP_INFO.txt
```

The archive is written under `OMNILOGY_DATA_DIR/backups` (temporary on
Streamlit Cloud), then uploaded to `OMNILOGY_BACKUP_S3_BUCKET` under
`omnology-backups/`. The Settings page offers a direct HTTPS download for the
current session.

Before creating a production backup, the app requires a configured private
backup bucket separate from the uploads bucket. In local mode the archive stays
local.

Supabase Storage Free counts both buckets against 1 GB and caps a single file at
50 MB. OMNILOGY's 800 MB application ceiling also includes the backup bucket, so
retained archives reduce the space available for research uploads. The app
warns administrators when usage reaches 80%, refuses new research uploads above
the ceiling, and never deletes research or upgrades billing automatically. Keep
the backup archive below the provider's per-file limit; prune old archives
according to the operator's retention policy.

### From GitHub Actions or an operator machine

```powershell
$env:OMNILOGY_ENV = "production"
$env:OMNILOGY_DATABASE_URL = "postgresql://…"
$env:OMNILOGY_STORAGE_BACKEND = "s3"
# …all OMNILOGY_S3_*, SMTP, HTTPS URL, secret key and backup-bucket settings…
.\.venv\Scripts\python.exe scripts\run_production_backup.py --data-dir "$env:TEMP\omnology-backup"
```

The optional workflow `.github/workflows/backup.yml` runs this command with
repository secrets. Run it manually first. To schedule it, add an `on.schedule`
cron entry only after a manual run has succeeded and the retention policy is
agreed:

```yaml
on:
  workflow_dispatch:
  schedule:
    - cron: "17 3 * * *"   # daily at 03:17 UTC; enable deliberately
```

GitHub Actions is free for standard runners in public repositories; private
repositories draw from the plan's included compute. The workflow does not
publish the archive as a GitHub artifact, because artifacts would be another
copy of personal data.

### Consistency note

The database snapshot is read in a repeatable-read transaction, then managed
objects are listed and archived. A file uploaded between those two steps can
appear in the archive without a database row; a file deleted in that gap could
be missing. This does not corrupt the database, but for a maximally consistent
archive, create backups during a quiet period or temporarily disable uploads.
The restore verifies database row counts and the archive's file count.

## 4. Restore procedure

### Safety rules

- Restore into an **empty** database and, preferably, a **new empty** upload
  bucket.
- Never point a restore at the live production database unless you have stopped
  writes and accepted the data-loss decision.
- `--allow-nonempty` bypasses the emptiness check. It exists only for a
  verified disaster-recovery decision; it is not an upgrade path.
- Keep the archive private. It contains emails, password hashes and private
  research.

### Steps

1. **Preserve evidence.** If an incident caused the loss, export provider logs
   and record the UTC time before changing anything.
2. **Create an empty Neon database** in the chosen region. Do not run the app
   against it yet.
3. **Create an empty private Supabase Storage uploads bucket**, or confirm the
   target bucket is empty. The restore writes objects through the configured
   backend.
4. **Configure the restore environment** on a trusted machine with the
   repository and `.venv`:

   ```powershell
   $env:OMNILOGY_ENV = "production"
   $env:OMNILOGY_DATABASE_URL = "postgresql://…new-empty-database…"
   $env:OMNILOGY_DATABASE_SSL = "require"
   $env:OMNILOGY_STORAGE_BACKEND = "s3"
   $env:OMNILOGY_S3_ENDPOINT_URL = "https://…storage.supabase.co/storage/v1/s3"
   $env:OMNILOGY_S3_REGION = "…project-region…"
   $env:OMNILOGY_S3_ACCESS_KEY_ID = "…"
   $env:OMNILOGY_S3_SECRET_ACCESS_KEY = "…"
   $env:OMNILOGY_S3_UPLOAD_BUCKET = "…new-empty-uploads-bucket…"
   $env:OMNILOGY_BACKUP_S3_BUCKET = "…private-backups…"
   $env:OMNILOGY_SECRET_KEY = "…32+ random characters…"
   $env:OMNILOGY_PUBLIC_BASE_URL = "https://…"
   # SMTP and setup token are also needed because production refuses incomplete settings.
   ```

5. **Download the chosen archive** from the private backup bucket to a trusted
   local path. Confirm its size and timestamp.
6. **Run the restore CLI:**

   ```powershell
   .\.venv\Scripts\python.exe scripts\restore_backup.py --zip "C:\secure\omnology_backup_YYYYMMDD_HHMMSS.zip"
   ```

   A successful run prints the manifest counts and row totals. It refuses a
   non-empty application database, an unknown backup format, a table mismatch or
   a file-count mismatch.
7. **Verify the restored data:**

   ```powershell
   $env:OMNILOGY_DATABASE_URL = "postgresql://…new-empty-database…"
   .\.venv\Scripts\python.exe -c "from database.connection import SessionLocal; from database.models import User, Repository, ResearchDocument; s=SessionLocal(); print(s.query(User).count(), s.query(Repository).count(), s.query(ResearchDocument).count()); s.close()"
   ```

   Open a restored document through the app and compare its SHA-256 in the
   document record. Do not rely only on row counts.
8. **Point the app at the restored stores.** Update the Streamlit secrets
   (`OMNILOGY_DATABASE_URL`, `OMNILOGY_S3_UPLOAD_BUCKET`) and reboot. If the old
   bucket is intact, you may keep using it; the restore must have written all
   archived objects before the app is reopened.
9. **Create a fresh backup** immediately and verify it restores into another
   empty database.
10. **Communicate** the recovery, any data loss window and required password
    resets. If credentials may have leaked, rotate the database password,
    Supabase S3 keys, SMTP key, setup token and deployment secret before
    reopening.

### Restore drill evidence

`scripts/verify_backup_restore.py` was run on 2026-12-09 against a real
temporary PostgreSQL 16 server:

- source: 1 user, 1 repository, 1 document, 1 managed file;
- backup: 11 logical rows, 1 file;
- restore through `scripts/restore_backup.py` into a separate empty database;
- restored document text `Excavation layer II: carbonised grain sample 47.`
  with the same SHA-256;
- a second restore was correctly refused with “The target database is not
  empty.”

The documented result was `BACKUP_RESTORE_OK`. This proves the format and
restore path in a controlled PostgreSQL environment; it does not prove recovery
from a real provider outage.

## 5. Provider recovery options

### Neon

- **Instant restore / PITR:** Free includes up to 6 hours of history and 1 GB of
  changes. Use the Neon console's restore/branch features; confirm the target
  time and branch before switching the app.
- **Manual snapshot:** Free includes one manual snapshot. It covers PostgreSQL,
  not Supabase Storage files.
- **Quota suspension:** when compute/egress is exhausted, connections fail with
  SQLSTATE `53000` until the next period or an upgrade. Export before
  downgrading; do not assume data is gone.

### Supabase Storage

- Keep both buckets private and configure lifecycle/retention for backups.
- Supabase's S3 protocol does not expose S3 versioning semantics. If
  provider-side object versioning is available in the current plan, enable it
  through the provider controls; deleting an object through S3 is otherwise
  permanent.
- The application backup is the cross-store recovery mechanism. Supabase
  Storage copies alone do not restore the PostgreSQL rows.
- Free projects pause after a week without activity. A paused project is not a
  substitute for a backup; export important archives before long inactivity.

### Streamlit Community Cloud

- The filesystem is ephemeral. Rebooting or redeploying loses local backups and
  temporary files.
- If the platform is unavailable, the data in Neon/Supabase Storage remains;
  there is no automatic secondary host in this design.
- Community Cloud logs have limited retention. Export incident-relevant logs
  promptly.

## 6. Retention and secure destruction

- Local archives are trimmed to `OMNILOGY_BACKUP_RETENTION` (default 5).
- The private backup bucket is never public. Add a lifecycle rule that matches
  the operator's policy, for example expire after 30 or 90 days.
- Backups contain personal data. Deletion of an account does not retroactively
  erase old archives; they expire on the retention schedule. Document this in
  the privacy notice.
- Securely delete local copies and temporary restored files when the drill is
  complete. Do not place archives in Git, chat, email attachments or public
  issue trackers.

## 7. Known recovery limitations

1. No automated continuous replication on the free stack.
2. Neon Free PITR is short (6 hours, 1 GB of changes); manual logical backups
   are the longer-term protection.
3. The backup archive is a point-in-time exercise; it is not encrypted by
   OMNILOGY. Protect it with provider controls, device encryption and access
   policy.
4. Restore verifies table/file counts, not every byte of every object. Compare
   critical document hashes during a drill.
5. A restore can take longer than the free compute window if the archive is
   large or the network is slow; monitor the provider quotas.
6. There is no tested one-click restore inside Streamlit Cloud. The CLI is the
   supported path.

## 8. Recovery checklist

- [ ] Incident time and scope recorded; logs preserved.
- [ ] Writes stopped to the damaged store.
- [ ] New empty database/bucket created.
- [ ] Archive downloaded from the private backup bucket over HTTPS.
- [ ] Restore CLI completed with matching manifest.
- [ ] Application row counts and a real document hash verified.
- [ ] App secrets repointed and the app rebooted.
- [ ] Sign-in, private-data isolation and upload/download verified.
- [ ] Fresh backup created and restore-tested.
- [ ] Credentials rotated if compromise is possible.
- [ ] Users/authority notified as required.
- [ ] Post-incident notes and any regression tests added.
