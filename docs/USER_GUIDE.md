# OMNILOGY User Guide

This guide reflects the functional local build. Start the application from the project folder:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1
```

Open <http://localhost:8501>. Add `--server.port 8502` if port 8501 is already in use.

## 1. First-run setup

On a fresh installation OMNILOGY shows **Create the platform administrator** instead of a login page.

- Choose a unique username, display name, email and password.
- Password: 12+ characters with upper case, lower case, a number and a symbol.
- The first account is the administrator.
- Demonstration research is optional and checked by default. Leave it checked to explore the
  interface, or clear it to start with an empty network.

There is no default password. After setup, the administrator can sign in and use **Settings**.

## 2. Signing in and registering

The landing page offers:

- **Sign in** with username or email.
- **Create account** — public registration creates a `researcher` account.
- **Continue as visitor** — public discovery, search, museum, graph and discussions in read mode.

Registration requires acknowledgement that unverified contributions are not established facts.
Research interests and profile details can be added under **Settings → Profile**.

On a production deployment with email verification enabled, a new account cannot sign in until the
emailed link is used. If the email does not arrive, wait a moment and use **Resend verification** on
the sign-in page (rate-limited). Check the spam folder first; the free email tier can be filtered.
**Forgot password** sends a single-use reset link that expires after 60 minutes. The response is the
same whether or not the address exists, to avoid revealing accounts.

Repeated failed sign-ins lock the account for 15 minutes. If you are locked out, wait, then use the
password-reset link. Contact the operator only through the published privacy/support address.

### Roles

| Role | Practical access |
|------|------------------|
| Visitor | Public discovery, public repository pages, discussions read |
| Researcher | Create repositories, upload, propose, discuss, join organisations, use the assistant |
| Contributor | Same research capabilities; used as an editorial distinction |
| Moderator | Researcher capabilities + hide/restore comments and resolve content reports |
| Administrator | All capabilities, user role/status management, demo data and backups |

The administrator can change roles or deactivate accounts in **Settings → Administration**.
Deactivation blocks sign-in but does not delete research.

## 3. Create and publish a research repository

1. Open **Research repositories → Create repository** (or the dashboard quick action).
2. Enter a title, description, domain/subcategory, visibility, licence, language and optional
   coordinates/organisation.
3. Add tags and save. New repositories are empty drafts.
4. Open the repository workspace to add contributions, documents, discussions, proposals, locations
   and collaborators.
5. In **Repository settings**, set visibility to **Public**, then set publication status to
   **Published**.

Rules:

- Private repositories never appear in public discovery or public search.
- Setting a published repository back to Private automatically unpublishes it.
- Archiving hides it from normal discovery while retaining the record.
- Deleting requires typing the exact title. It is a soft delete: administrators can still recover the
  row offline, and files remain on disk.
- Collaborators can edit content but only the owner/administrator can manage collaborators or delete.

## 4. Contributions and evidence

Use **Contributions** or the repository **Contributions** tab.

Each contribution records:

- type (paper, thesis, field observation, artifact/fossil/plant/animal record, map, dataset and more),
- category, description, research date,
- sources and provenance,
- rights/licence and visibility,
- review status and tags.

Contributions start as **Unverified**. Repository editors can set **Community Reviewed**,
**Editor Verified** or **Disputed**. This is a workflow label, not independent verification.

Private contributions on a public repository are visible only to editors/collaborators.

A contribution with linked documents cannot be deleted until those documents are detached or removed.

## 5. Documents

In **Documents**:

1. Choose a supported file.
2. Add an optional description and link it to a contribution if relevant.
3. Upload. The file is validated, stored under a random name and hashed with SHA-256.
4. Text is extracted locally for PDF, DOCX, TXT, CSV and Markdown.

Supported formats include PDF, DOCX, TXT, CSV, Markdown, images (PNG/JPEG/GIF/WebP/TIFF),
MP4/WebM, GeoJSON and GLB/glTF. The default limit is 50 MB per file.

- **Replace** uploads a new version and retires the previous row (`is_current=False`). The old file
  is preserved.
- **Retire** removes a file from the current set without deleting it.
- Version numbers are retained and can be reviewed in version history.
- Scanned PDFs are not OCR'd; if extraction finds no text, the file is still preserved and marked
  accordingly.
- Do not upload confidential material unless you trust everyone with access to `data/` and backups.

## 6. Discover and search

**Explore → Search research** searches only public, published, non-deleted research.

- Enter terms and optionally filter by domain, author, tag and publication date.
- **Exact keyword match** means a query term occurs in metadata or extracted document text.
- **Similarity suggestion** means TF-IDF lexical similarity; shared words are not proof of agreement.
- Disclosed related-term expansion may add curated synonyms. The expansions are shown.
- A blank query lists recently published research.

**Compare records** accepts 2–5 repositories you can access. It shows shared keywords, metadata and
pairwise lexical similarity. Read the non-equivalence disclaimer; this is not a plagiarism checker
or a scientific validation tool.

## 7. Classification

Repository pages show a suggested domain based on transparent keyword evidence, with confidence and
supporting terms. It is a heuristic suggestion only. Confirm or correct the domain manually; the
suggestion is not a trained semantic model and is not evidence of accuracy.

## 8. Revisions, restore and forks

**Version history** records repository metadata changes with actor, time, change description and
field diffs.

- Revisions are append-only.
- Restoring old metadata creates a **new** revision; it never erases intermediate history.
- Documents have their own version sequence and file links in revisions.
- Every contribution create/update/delete records a repository revision.

**Forks**:

1. Open a published public repository.
2. Choose **Fork** and provide a title.
3. The fork is created as your **private draft**, with copied contributions, documents and
   attribution to the original.
4. Publish it only after reviewing and editing the copied material.

Private or draft repositories cannot be forked.

## 9. Proposals and review

Non-editors can submit a proposal on a repository: additional evidence, correction, updated document,
new observation, new reference or metadata change.

- Proposals appear in the repository **Proposals** tab.
- Repository editors can accept, reject, request changes or add a review comment.
- A proposer cannot review their own proposal (moderators are the documented exception at the
  service level). Other repository editors review it.
- Accepting records the decision and notifies the proposer. It does **not** silently alter the
  research record. The editor applies the change through normal editing/revision workflows.

## 10. Discussions, answers and moderation

**Discussions** supports general threads and repository-linked threads.

- Signed-in users can create a discussion and comment.
- A discussion can be marked as a question; the author, a repository editor or moderator can accept
  one answer. Accepted answers are highlighted and the thread becomes **Answered**.
- Authors/editors can close threads; closed or locked threads reject new comments.
- Report a discussion/comment for moderator review.
- Moderators can hide/restore comments and resolve/dismiss reports. Hidden comments remain stored.
- Do not post personal, confidential or unlawful material.

## 11. Digital museum

Open **Digital museum** to browse collections and object records. Signed-in users can create
collections and document objects with:

- title, description, category, context and provenance,
- rights/licence,
- location and source details,
- a primary image,
- additional downloadable media (scans, video, 3D models, documents).

Object creators and moderators can edit or add media. OMNILOGY does not verify ownership, legal title
or cultural-heritage permissions. Record only material you are authorised to publish.

## 12. Knowledge graph

**Knowledge graph** shows typed entities (sites, artifacts, species, fossils, people, civilisations,
events, publications and more) and relationships such as *Discovered at*, *Located in*, *Associated
with* and *Published in*.

- Public views exclude entities whose linked repository is private/unpublished.
- Signed-in users can create entities and relationships with sources and provenance notes.
- The graph is a navigational aid, not proof that a relationship is true.
- Relationship tables include source notes; verify each claim in its original record.

## 13. Analytics

**Analytics** computes public metrics from actual rows:

- public repositories, contributions, documents, researchers, organisations, museum objects and topics,
- domain distribution with **real** and **demo** counts,
- publication trends, popular topics, contributor activity, geographic records and revision activity.

Private/draft records are excluded. Demonstration records are reported separately. No placeholder
statistics are generated.

## 14. Profiles and organisations

**Settings → Profile** edits display name, biography, research interests, website, location, ORCID and
affiliation. Websites and ORCID are validated.

The public profile lists public repositories and genuine output counts; demo-owned repositories are
reported separately. **Organizations** lists public organisations and their public repositories.
Signed-in users can create organisations, join them and set an affiliation.

## 15. Local research assistant

**Research assistant** answers only from indexed text in public documents.

- It uses TF-IDF retrieval and returns verbatim passages with repository, author and document labels.
- If no passage matches, it says so. It does not invent citations, statistics or findings.
- It does not call an external AI service.
- Verify every passage in the original document before citing or acting on it.

## 16. Settings and administration

### Profile
Display name, biography, interests, website, location, ORCID, affiliation.

### Security
Change password with current-password confirmation. The change signs out other sessions. The panel
also shows whether the account's email is verified.

### Delete account
Enter the current password and type `DELETE`. OMNILOGY anonymises the account and profile, removes
memberships, bookmarks, notifications and tokens, deactivates sign-in and **keeps authored research**
with a pseudonymous attribution so public citations and revision history remain. The last active
administrator cannot delete their account. Backups made before deletion retain the old data until
the backup retention period ends.

### Administration (administrators)
- Load or remove fictional demonstration data.
- Create/download a local ZIP backup, or a production logical backup uploaded to the private
  backup bucket.
- Change user roles and activation status.
- View open content reports under **Moderation** (moderators/administrators).

### Demonstration data
The seed creates fictional repositories, documents, accounts, organisations and museum objects. All
demo records carry a **DEMONSTRATION —** title prefix and are flagged in the database. Removal deletes
only demo records/accounts/files. Genuine records survive.

### Backup and restore

Local mode:

1. **Settings → Administration → Create backup now**.
2. Download the ZIP if desired.
3. To restore: stop Streamlit; make a safety copy of current `data/`; extract the ZIP; replace
   `data/database/omnology.db` and `data/uploads/` with the backup copies; restart.

Production mode creates a portable logical archive of every application table plus all managed
objects, and uploads it to the separate private backup bucket. It is not restored by extracting
files over the app. Follow [BACKUP_RECOVERY.md](BACKUP_RECOVERY.md): create an empty database and
bucket, then run

```powershell
.\.venv\Scripts\python.exe scripts\restore_backup.py --zip <archive.zip>
```

The CLI refuses a non-empty application database, checks the manifest/file count and resets
PostgreSQL sequences. Administrators can also trigger a backup outside Streamlit with
`scripts/run_production_backup.py` or the manual GitHub Actions workflow.

Backups contain private data and password hashes. Store them securely; never attach one to an
issue, chat or public repository.

## 17. Troubleshooting

| Symptom | Checks |
|---------|--------|
| Port already in use | Add `--server.port 8502` |
| App shows first-run setup unexpectedly | The local database has no users; check you are using the intended `data/` folder |
| Login fails | Confirm account is active; passwords are case-sensitive; try username or email |
| Upload rejected | Check extension, actual file signature, size limit and number of files |
| Text not searchable | Only current public documents with successful extraction are indexed; scanned PDFs need OCR |
| Page shows a generic error | Read `data/logs/omnology.log`; do not post passwords or private research |
| Demo data removal leaves files? | The operation removes demo files it knows about; check the log for missing-file warnings |
| Need to move the app | Copy the project **and** the `data/` directory; keep the same relative layout or set `OMNILOGY_DATA_DIR` |
| Verification email missing | Check spam; confirm the sender/domain is verified at the email provider; resend from the sign-in page; the provider's free daily limit may be exhausted |
| App says production configuration is locked | A required secret is missing or invalid; the page lists each item. Fix Streamlit secrets and reboot |
| “Research database is temporarily unavailable” | PostgreSQL is suspended, the connection string/TLS is wrong, or quota is exhausted; check the provider console |
| First request after inactivity is slow | PostgreSQL free tier scales to zero after 5 minutes and the free host sleeps after 12 hours without traffic |
| Restore says the database is not empty | Restore requires a fresh empty database; do not bypass the check without a documented disaster-recovery decision |

### Local-only safety
Use the `--server.address 127.0.0.1` binding. Do not expose the app to a network until you have TLS,
access control and backups appropriate to your environment. Production must use the readiness gate,
PostgreSQL and private object storage; see [DEPLOYMENT.md](DEPLOYMENT.md) and
[SECURITY.md](SECURITY.md).
