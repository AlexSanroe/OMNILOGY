# OMNILOGY Privacy and Data Handling

This is a **deployment template and engineering description**, not legal advice.
A public operator must review it against applicable law (for example GDPR, UK
GDPR, CCPA/CPRA or local research-ethics rules), fill every bracket, and publish
the final policy with a real contact and controller identity.

## 1. Who is responsible

- Controller / operator: `[organisation or individual]`
- Contact for privacy requests: `[email address]`
- Public app URL: `[https://…]`
- Effective date: `[YYYY-MM-DD]`

OMNILOGY is open research infrastructure. It is not a peer-review body, a
scientific authority or a data broker. User submissions are unverified by
default.

## 2. Data processed

| Category | Examples | Source |
|----------|----------|--------|
| Account data | username, email, display name, bcrypt password hash, role, verification state, timestamps | User registration and sign-in |
| Session/security data | session identifiers in Streamlit state, `session_version`, login-failure records, IP address when exposed by the proxy, audit events | Use of the service |
| Research content | repositories, contributions, documents, extracted text, revisions, discussions, proposals, museum records, knowledge-graph entities | Users |
| Uploaded files | PDFs, documents, images, video, 3D/geo files and their metadata/hashes | Users |
| Profile/organisation data | biography, research interests, website, location, ORCID, affiliations | Users |
| Communications | verification and password-reset email address/content; support messages if a contact is published | Users/operator |
| Technical logs | application errors, database/storage health, deploy logs, request metadata held by providers | Automatic |

Do not upload special-category or highly sensitive personal data unless the
operator has a lawful basis and appropriate safeguards. OMNILOGY has no
specialised workflow for ethics approval, consent records or health data.

## 3. Purposes and legal bases

Typical purposes (the operator must confirm the applicable basis):

- provide accounts, authentication, email verification and password recovery;
- publish and preserve research records chosen by users;
- maintain provenance, revisions, moderation and abuse prevention;
- secure the service, investigate incidents and enforce terms;
- back up and restore the service;
- comply with legal obligations and respond to rights requests.

Possible legal bases: contract/terms, legitimate interests in operating and
securing a research platform, consent where required, and legal obligation.
Public research publication may involve additional copyright, ethics or
institutional rules.

## 4. Processors and international transfers

The reference zero-budget deployment uses:

| Provider | Role | Data | Location / note |
|----------|------|------|-----------------|
| Streamlit Community Cloud (Snowflake) | Application hosting, logs, platform telemetry | Session traffic, app logs, secrets | Hosted in the United States; platform documentation states usage statistics are gathered |
| Neon (Databricks) | PostgreSQL database | Account, research metadata, audit and security rows | Operator selects the project region |
| Supabase Storage | Private object storage and private backup bucket | Uploaded files, backup archives | Supabase project region selected by the operator; keep buckets private and use S3 access keys |
| Brevo | SMTP transactional email | Email address, username, verification/reset link | EU/other locations depending on account; check current terms |
| GitHub | Source code, optional CI/backup workflows and secrets | Repository code, workflow logs, backup job metadata | Global; do not commit personal data |

The operator must sign or accept each provider's data-processing terms, choose
regions deliberately, document transfer mechanisms where required, and update
this table if the stack changes. No provider is a party to this repository.

## 5. Retention

Suggested defaults (adjust to the operator's policy and law):

- active account data: while the account remains active;
- login-failure rows: operational window, then periodic deletion;
- audit events: 12 months unless needed for an incident;
- research records: while published, and after account deletion as described
  below;
- application logs: provider retention plus any exported copy, minimised;
- production backups: local retention count (default 5 archives) and the
  backup-bucket lifecycle policy chosen by the operator;
- deleted/anonymised account row: retained to preserve research attribution.

Deletion is not instantaneous across backups. A backup created before a
deletion can retain the old data until it is rotated out. The free Neon plan's
point-in-time window is short; the application's own archives are the main
longer-term copy.

## 6. Account deletion and research provenance

A signed-in user can delete their account from Settings after confirming their
password and typing `DELETE`. OMNILOGY:

- anonymises username, email, display name, biography, interests, website,
  location, ORCID, avatar and password;
- removes organisation memberships, bookmarks, notifications and auth tokens;
- deactivates the account and revokes sessions;
- **retains authored research records** with a pseudonymous attribution so
  public citations and revision history do not silently disappear.

The last active administrator cannot delete their account. To erase specific
research content, use the normal deletion/moderation workflow before deleting
the account, or contact the operator. Legal erasure rights may require a
documented manual process that balances privacy against research provenance and
other lawful retention duties.

## 7. Cookies, sessions and telemetry

OMNILOGY itself does not set advertising cookies or run a third-party analytics
script. Streamlit uses a session to keep a signed-in user connected. Streamlit
Community Cloud's platform configuration gathers usage statistics and keeps
cloud logs; the operator should disclose this and link to the provider's
privacy notice. A local deployment sends no such platform telemetry when
`gatherUsageStats` is disabled.

## 8. Security

Passwords are bcrypt-hashed. Private files are served only after permission
checks. Supabase Storage buckets are private. PostgreSQL connections use TLS in
production. No system is perfectly secure; see [SECURITY.md](SECURITY.md) for
controls, residual risks and incident guidance.

## 9. Rights and requests

Depending on jurisdiction, individuals may have rights to access, correct,
delete, restrict, object, port or complain. The operator should provide a
verified request channel and respond within the statutory period. Requests may
be limited by research-provenance, legal-retention or other lawful obligations.
The operator must not confirm an account's existence to an unverified
requester.

## 10. Children and vulnerable people

The service is intended for researchers, students, institutions and independent
contributors. The operator must set a minimum age and obtain any required
parental/guardian consent. Do not publish identifiable personal data about
children or vulnerable people without a lawful basis and appropriate
safeguards.

## 11. Changes

Material changes should be dated, communicated in the app, and reflected in the
public policy. Continuing to use the service after a lawful change does not
override rights that require fresh consent.
