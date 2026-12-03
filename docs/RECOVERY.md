# Setup and recovery notes

These instructions describe the Phase 0 baseline, confirmed Phase 1 local database setup, Phase 2 backend foundation, and the unapplied Phase 3 database design. Do not download or use a dataset until its license and provenance have been reviewed.

## Clean checkout

1. Clone or check out the local Git repository into `KrishiNetra`.
2. Confirm the checkout is on the intended phase checkpoint and has no unexpected tracked local changes.
3. Install/use Python 3.12, then recreate the ignored virtual environment from the repository root:

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python --version
   ```

4. Recreate local configuration from the documented variable list when one is defined. Never restore secrets from Git history or commit an `.env` file.
5. Restore or recreate PostgreSQL/PostGIS using the documented local setup below. Preserve existing extension objects; inspect the Alembic revision and apply only approved outstanding migrations.
6. Restore approved datasets and model artifacts only from their documented, rights-reviewed sources. Keep raw data and generated weights outside Git.

## Git checkpoints

- Keep a reviewable checkpoint at the end of each authorized phase.
- Use descriptive commit messages that identify the completed phase.
- Check `git status` before staging. Do not stage secrets, farmer images, datasets, database backups, virtual environments, or model artifacts.
- If a local file is ignored, verify that it is truly generated/private data before forcing it into Git.

## Database recovery

### Confirmed local setup

- Native Windows PostgreSQL **18.6** with PostGIS **3.6.2**.
- Database: `krishinetra_dev`, local development endpoint `127.0.0.1:5432`.
- PostGIS is enabled; `postgis_full_version()` and a spatial geometry check have succeeded.
- Existing PostGIS schemas and objects are preserved. `public` remains owned by `pg_database_owner`; `topology` and `tiger` remain owned by `postgres`.
- Existing `public` schema grants were inspected and left unchanged (USAGE to PUBLIC, no CREATE).
- Login roles: `krishinetra_migrator` and `krishinetra_app`. Both are LOGIN, NOSUPERUSER, NOCREATEDB, and NOCREATEROLE, and have CONNECT on `krishinetra_dev`. Passwords are local-only; never put them in commands, source files, environment variables, logs, or Git. Use `psql`'s `\password` command to set a role password interactively, or `-W` to request a connection password prompt.
- Runtime connectivity with `krishinetra_app` and migration-role connectivity with `krishinetra_migrator` have both passed checks.
- Schema `app` is owned by `krishinetra_migrator`. PUBLIC access to `app` is revoked; `krishinetra_app` has USAGE and no CREATE on this schema. No application tables existed before permission testing; the temporary permission probe was dropped and verified absent.
- Default privileges for objects created by `krishinetra_migrator` in `app` grant `krishinetra_app` SELECT, INSERT, UPDATE, and DELETE on tables, and USAGE and SELECT on sequences.
- Effective permissions were tested: the app role successfully performed SELECT, INSERT, UPDATE, and DELETE, including identity-sequence USAGE. Its CREATE TABLE in `app` and CREATE SCHEMA attempts were denied as expected. The temporary probe table was removed. These tests did not alter PostGIS-owned schemas or objects.
- Alembic revision `0001_backend_foundation` is applied and verified in `app.alembic_version`. After migration, the existing PostGIS schemas and all five PostGIS extensions were verified present. The revision creates no domain tables.
- Full backup/restore verification is deferred until after the first application migration. Keep all backups outside the repository.

Connect interactively without embedding credentials:

```powershell
& 'C:\Program Files\PostgreSQL\18\bin\psql.exe' -W -h 127.0.0.1 -p 5432 -U krishinetra_app -d krishinetra_dev
```

For migration administration, use the same command with `-U krishinetra_migrator`. Enter the password only at the interactive prompt. Do not use `postgres` as the application connection role.

### Backup and restore checkpoint

After the first migration and representative application data exist, create a custom-format backup outside the repository. `pg_dump -W` prompts for the selected database role's password:

```powershell
& 'C:\Program Files\PostgreSQL\18\bin\pg_dump.exe' -W -h 127.0.0.1 -p 5432 -U postgres -Fc -f '<backup-path-outside-repository>\krishinetra_dev.dump' krishinetra_dev
```

Restore only into a new, separate verification database; never overwrite the development database. Enable PostGIS there only if it is not included in the restored database, and do not drop or recreate extension-owned objects. Verify representative application rows, `postgis_full_version()`, and a spatial query before treating recovery as successful. Record the tested commands and outcome after that checkpoint. Database backups are private artifacts and must remain untracked.

### GDAL_DATA diagnostic

The GDAL_DATA warning remains unresolved. The machine-level `GDAL_DATA` points to `C:\Program Files\PostgreSQL\18\gdal-data`, and the directory exists, but the PostgreSQL service process environment was not inspected. No machine setting was changed and the service was not restarted. If investigating further, recheck `postgis_full_version()` through a local authenticated `psql` session. A service restart may be needed for a process to inherit an environment change, but requires explicit approval because it interrupts database availability. Do not change machine settings or restart the service without approval.

## Backend foundation setup

The API package lives under `services/api/krishinetra_api`. Python dependencies are declared in the root `pyproject.toml` and locked in `uv.lock`; dependencies are installed in the Python 3.12 `.venv` using `uv`.

From the repository root in PowerShell, using the existing Python 3.12 `.venv`:

```powershell
.\.venv\Scripts\Activate.ps1
python -m pip install 'uv>=0.6,<1'
uv sync --locked --extra dev
```

When changing dependencies, update and review `uv.lock` with `uv lock`, then install exactly the locked set with `uv sync --locked --extra dev`.

Phase 3 declares GeoAlchemy2 0.20.0 for PostgreSQL/PostGIS geography mappings; it is included in `uv.lock`, and `uv sync --locked --extra dev` succeeded. The safe suite passed (45 passed, 2 skipped), and the PostgreSQL integration tests passed separately (2 passed, zero warnings). Ruff, formatting, compilation, and `git diff --check` passed. Revision `0002_core_database_design` remains unapplied. See [DATABASE_DESIGN.md](DATABASE_DESIGN.md) for its tables, constraints, spatial behavior, privacy boundaries, and safe test procedure.

The application reads only non-secret connection settings: `KRISHINETRA_DB_HOST`, `KRISHINETRA_DB_PORT`, `KRISHINETRA_DB_NAME`, and `KRISHINETRA_DB_CONNECT_TIMEOUT`. Passwords are prompted with no echo using `getpass`, used to build a SQLAlchemy `URL.create()` value in memory, and must never be stored in environment variables, files, command arguments, logs, or Git. Do not create a `.env` file for credentials.

Start the local API without reload; it prompts for the `krishinetra_app` password:

```powershell
python -m krishinetra_api
```

Phase 2 verification passed: 15 tests, Ruff linting, formatting, and Python compilation. Rerun checks with:

```powershell
uv run --locked --extra dev ruff check .
uv run --locked --extra dev ruff format --check .
uv run --locked --extra dev pytest
```

Alembic prompts for the `krishinetra_migrator` password. Its version table is configured in the existing `app` schema, and schema discovery is limited to `app`. Revision `0001_backend_foundation` is applied and verified in `app.alembic_version`; its upgrade and downgrade functions are no-ops and it creates no domain tables. Never create the existing schema or recreate PostGIS extensions, and do not run migrations against `public`, `topology`, or `tiger`.

Phase 3 adds revision `0002_core_database_design`, which creates only KrishiNetra-owned tables and indexes in the existing `app` schema. It does not create a schema or extension and has not been applied. Review the migration SQL before applying it with the migrator role.

## Dataset and model recovery

- Keep a manifest for every dataset with source URL, version, access date, license/rights evidence, provenance, labels, and any restrictions.
- Do not commit raw dataset files. Re-download only after the rights audit is complete and retain the approved source/version details.
- Keep generated model artifacts outside Git. Record model version, training data manifest, evaluation results, and artifact location in the corresponding model card/release record.

## Demo data recovery

Demo fixtures should be reproducible and use fictional farmer identities and sample locations. Label simulated records explicitly. Distinguish simulated predictions and reviews from predictions made by the running model and reviews performed in the demo. Label fixture weather separately from live weather-derived risk assessments.
