# Database migrations

OMNILOGY uses a small, explicit migration strategy built around SQLite and
SQLAlchemy rather than a heavyweight migration framework.

- `database/initialization.py` creates the initial schema with `create_all`.
- `schema_meta.schema_version` records the installed schema version.
- Future releases must add a numbered, non-destructive migration function to
  `initialization.py` before incrementing `SCHEMA_VERSION`.
- Never drop a production database to apply an upgrade. Back it up first:
  SQLite is stored at `data/database/omnology.db`; uploaded research files are
  under `data/uploads/`.

The initial release is schema version **1**. No destructive migrations exist.
