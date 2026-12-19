# One-off scripts archived 2026-12

These scripts were ad-hoc rename/repair helpers used during the console schema
normalisation (module prefixes, FK repair, import fixes, and migration-test
rewrites). They are preserved for historical audit only.

**Do not run them against a current checkout or database.** They hard-code
intermediate names from migrations `0030`–`0041` and assume a transient
tree state; current schema changes must go through Alembic migrations.

Current, supported scripts remain in `scripts/` itself:

- `dump_schema_sql.py` — regenerate the SQLite/PostgreSQL init SQL from Alembic.
- `validate_catalog_schema.py` — validate a live parameter catalog.
- `validate_scenarios.py` — validate scenario catalog fixtures.

Restore a script only for archaeology in an isolated worktree.
