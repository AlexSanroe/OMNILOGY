# Provider Evaluation and Free-Tier Limits

**Checked:** 2026-12-09 (UTC) against the providers' public documentation.
Provider terms and limits change without notice. Re-check before launch and at
least monthly while operating on free plans.

The reference stack is **Streamlit Community Cloud + Neon Free + Supabase
Storage Free + Brevo Free + GitHub**. Nothing in this repository purchases a
paid plan. Several account-creation, payment-method and email-deliverability
steps can only be confirmed by the operator; they are listed as unverified
below.

## 1. Summary

| Provider | Role | Free allowance used | Zero-budget verdict |
|----------|------|---------------------|---------------------|
| Streamlit Community Cloud | App hosting | Public app, shared CPU/memory, 12-hour idle hibernation | Viable for a small public app; resource and availability limits |
| Neon | PostgreSQL | 1 GB/project, 100 CU-hours/project/month, 5 GB egress/project/month | Viable for metadata-heavy OMNILOGY; scale-to-zero and quota suspension |
| Supabase Storage | Private uploads + backups | 1 GB file storage, 50 MB maximum file, 5 GB egress + 5 GB cached egress | Viable only with a strict application ceiling and small per-file backups |
| Brevo | SMTP verification/reset | 300 email sends/day | Viable for small registration volume; daily cap and deliverability risk |
| GitHub | Source/CI/optional backup | Public-repository standard Actions runners free; private plans include compute | Viable; use a public repository or monitor private compute |

Estimated recurring cost within these allowances: **$0/month**. Any overage,
paid upgrade, custom domain, dedicated IP, larger database or paid support
requires explicit operator approval.

## 2. Streamlit Community Cloud

Sources:

- <https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app>
- <https://docs.streamlit.io/deploy/streamlit-community-cloud/status>
- <https://docs.streamlit.io/deploy/streamlit-community-cloud/get-started>
- <https://docs.streamlit.io/deploy/streamlit-community-cloud/manage-your-app/app-settings>

Verified facts:

- Community Cloud is free for public apps and deploys from a GitHub repository.
- Resource limits, **as of February 2024**, are approximately:
  - CPU: 0.078 cores minimum, 2 cores maximum;
  - memory: 690 MB minimum, 2.7 GB maximum;
  - storage: no minimum, 50 GB maximum.
  The documentation explicitly says these may change without notice.
- Apps with **no traffic for 12 hours go to sleep**. A visitor sees a sleeping
  page and must click **“Yes, get this app back up!”**; anyone who can view the
  app can wake it.
- All apps are hosted in the **United States**; this is not configurable.
- Platform configuration overrides the repository:
  - `client.showErrorDetails = false`
  - `browser.gatherUsageStats = true`
  - `server.enableXsrfProtection = false`
  - `server.runOnSave = true`
- GitHub updates are rate-limited to no more than five per minute.
- The app must be deployed from a GitHub repository; private repositories need a
  read-only deploy key and the developer needs administrative repository
  permission.
- Secrets are managed in the app's settings and are not committed to Git.

Implications for OMNILOGY:

- The app must be designed for an ephemeral filesystem and a cold start. This is
  why PostgreSQL and Supabase Storage are mandatory in production.
- The platform's disabled XSRF setting and US log/telemetry location are
  residual risks that OMNILOGY cannot change on the free tier.
- Hibernation means the first visitor after 12 hours waits for a wake; this is a
  UX/availability limitation, not data loss.
- The 2.7 GB memory ceiling is shared with the Python process and Streamlit.
  OMNILOGY's capped corpus and low-memory setting reduce, but do not eliminate,
  the risk of a resource-limit restart.

## 3. Neon Free (PostgreSQL)

Sources:

- <https://neon.com/pricing>
- <https://neon.com/docs/introduction/plans>

Verified facts (page last updated 2026-12-08):

| Limit | Free plan |
|-------|-----------|
| Price | $0/month |
| Projects | 100 |
| Branches | 10 per project |
| Compute | 100 CU-hours per project/month |
| Autoscaling | Up to 2 CU (about 8 GB RAM) |
| Scale to zero | After 5 minutes of inactivity; cannot be disabled |
| PostgreSQL storage | 1 GB per project, 20 GB total across all projects |
| Public network transfer | 5 GB per project/month |
| Monitoring history | 1 day |
| Instant restore/PITR | 6 hours, up to 1 GB of changes per project |
| Manual snapshots | 1 |
| Scheduled backups | Not available on Free |
| Compliance/SLA | No SOC 2/ISO/SLA on Free |
| Support | Community |

When a Free project exhausts compute or network transfer, its compute is
suspended until the next billing period or an upgrade. Storage exhaustion makes
writes fail until space is freed; data is not deleted automatically.

Implications:

- OMNILOGY stores metadata, not file bytes, in PostgreSQL, so 1 GB is usable for
  a modest research community. Large full-text extractions and revision
  snapshots still consume storage.
- The 100 CU-hours are enough for a 0.25 CU compute running 400 hours/month, but
  not for an always-on larger compute. Scale-to-zero is automatic.
- A cold start after 5 idle minutes is normal. The app's pooled connection and
  pre-ping settings handle reconnects, but the first request may be slower.
- Free PITR is only 6 hours. The application's logical backup is the primary
  longer-term recovery mechanism.
- No scheduled provider backups on Free; the optional GitHub Actions backup or a
  manual operator routine is required.

## 4. Supabase Storage Free (private object storage)

Sources:

- <https://supabase.com/pricing>
- <https://supabase.com/docs/guides/storage/uploads/file-limits>
- <https://supabase.com/docs/guides/storage/s3/authentication>
- <https://supabase.com/docs/guides/storage/s3/compatibility>

Verified facts (checked 2026-12-09):

| Free allowance | Amount |
|----------------|--------|
| File storage | 1 GB per project |
| Maximum file size | 50 MB (global limit; bucket limits cannot exceed it) |
| Egress | 5 GB uncached + 5 GB cached per month |
| Active projects | 2 |
| Project pausing | After 1 week of inactivity |
| Database (not used by OMNILOGY) | 500 MB |
| S3 protocol | S3v4 signatures, path-style addressing, S3 access keys |

The S3 protocol is enabled in the project's Storage settings. Generated S3
access keys provide **full access to all buckets in the project and bypass
row-level security**. They are intended for server-side use only and are not
the same as the project `service_role` or `anon` JWT keys. Supabase's S3
protocol does not currently implement S3 versioning semantics; deleted objects
are permanent unless provider-side versioning is enabled through another
interface.

Implications:

- OMNILOGY never enables public bucket policies, public URLs, custom domains or
  public ACLs. Uploads and backups share the same 1 GB project allowance.
- The free **50 MB per-file** limit is the tightest constraint. A single
  research upload is capped at 50 MB by OMNILOGY, but a complete backup archive
  containing the database and all files can exceed 50 MB. Keep archives below
  the provider limit or accept that the remote upload will fail while the local
  archive remains.
- OMNILOGY enforces an **800 MB application ceiling** across the uploads bucket
  plus the backup bucket. It warns at 80%, refuses new research uploads above
  the ceiling, never deletes research and never upgrades billing. This leaves
  headroom below the 1 GB provider limit.
- Keeping five 100 MB backups would consume most of the allowance. Use a
  deliberate remote retention/lifecycle policy; the application trims local
  copies but does not silently delete remote archives.
- Free projects pause after a week without activity. A scheduled or manual
  backup routine must account for a paused project; reactivate it and verify
  access before relying on the archive.
- The upload path is tested against an in-process S3-compatible server
  (`moto`), not against the live Supabase project. Endpoint, region, S3 key
  scope, path-style requests, private-bucket enforcement and the 50 MB limit
  must be verified during the first credentialed deployment.

## 5. Brevo Free (SMTP)

Sources:

- <https://help.brevo.com/hc/en-us/articles/208580669-FAQs-What-are-the-limits-of-the-Free-plan>
- <https://www.brevo.com/free-smtp-server>
- <https://www.brevo.com/pricing/>

Verified facts:

- Free plan includes **300 email sends per day**.
- The daily limit resets each day; unused sends do not roll over.
- Transactional email beyond the daily limit enters a retry queue of up to
  1,000 emails; beyond that, delivery is not guaranteed.
- Brevo advertises no credit card required for the free SMTP plan and provides
  an SMTP relay plus transactional logs.
- A verified sender is required; domain authentication (SPF/DKIM) is strongly
  recommended for deliverability.
- Brevo's SMTP relay is `smtp-relay.brevo.com`, port 587 with STARTTLS.

Implications:

- Verification and reset emails are transactional. A few hundred new
  registrations/resets per day can exhaust the free allowance; the app's own
  per-account/per-IP limits reduce accidental bursts but do not reserve email
  quota.
- Shared-IP deliverability means a legitimate verification email can land in
  spam. Tell users to check spam and provide a support contact.
- The sender/domain must be verified before launch. Do not send from an
  unverified or spoofed address.
- The repository has not sent mail through a real Brevo account; only the SMTP
  code path and console/test behavior are verified locally.

## 6. GitHub

Sources:

- <https://docs.github.com/en/actions/concepts/billing-and-usage>
- <https://docs.github.com/en/actions/reference/limits>

Verified facts:

- GitHub Actions is free for standard GitHub-hosted runners in **public
  repositories** and for self-hosted runners.
- Private repositories receive included compute/storage depending on the plan;
  the current limits page lists GitHub Free with 500 MB artifact storage, 20
  concurrent standard jobs (5 macOS) and an included compute allowance. Excess
  private usage can be billed.
- Secrets are stored in GitHub and are not exposed in logs if used correctly.
- The repository's CI workflow uses a PostgreSQL service container and no
  production credentials.
- The optional backup workflow is manual by design and uses repository secrets.

Implications:

- A public repository is the zero-budget CI path. If the code must stay private,
  monitor included compute and avoid large matrices.
- The CI and backup workflows are configuration only until the repository is
  pushed and a workflow is run. No GitHub Actions run is claimed as evidence in
  this build.

## 7. What remains unverified

The following require real accounts/credentials and were **not** claimed as
tested in this environment:

1. Actual Streamlit Community Cloud deployment, public URL and wake-from-sleep
   behavior.
2. Actual Neon project creation, pooled connection string, region, TLS
   handshake, quota behavior and latency from Community Cloud.
3. Actual Supabase project creation, S3 key generation/scope, private-bucket
   enforcement, path-style compatibility, the 50 MB file limit and
   upload/download/backup through the real S3 endpoint.
4. Actual Brevo sender/domain verification, SMTP authentication, inbox
   placement and daily-limit behavior.
5. Whether Streamlit Community Cloud exposes a trustworthy client IP header for
   per-IP rate limits.
6. Free-tier billing/payment-method requirements at signup and provider
   enforcement under load.
7. GitHub Actions execution of the provided workflows.
8. Any penetration test, load test, uptime measurement or disaster recovery
   against real providers.

## 8. Recommendation

The stack is a credible **zero-budget small-community deployment**: a few
hundred users, metadata-heavy research records, modest file volume and manual
or daily backups. It is not a high-availability or large-scale public launch
platform. Before inviting the public:

- verify every provider account and limit in this document;
- keep Supabase Storage below the application's 800 MB ceiling (uploads plus
  backups) and Neon storage below 1 GB;
- run the first real deployment verification checklist in
  [DEPLOYMENT.md](DEPLOYMENT.md);
- test email delivery and the restore drill;
- publish the completed privacy notice and a real operator contact;
- monitor free-tier consumption and sleep/suspension events;
- obtain explicit approval before enabling any paid plan.
