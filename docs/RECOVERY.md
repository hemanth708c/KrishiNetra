# Setup and recovery notes

These instructions describe the Phase 0 baseline. Database setup and application dependency installation are pending. Do not download or use a dataset until its license and provenance have been reviewed.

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
5. Restore or recreate PostgreSQL/PostGIS using the selected Phase 0 setup method and the matching database backup/migration instructions once those are established.
6. Restore approved datasets and model artifacts only from their documented, rights-reviewed sources. Keep raw data and generated weights outside Git.

## Git checkpoints

- Keep a reviewable checkpoint at the end of each authorized phase.
- Use descriptive commit messages that identify the completed phase.
- Check `git status` before staging. Do not stage secrets, farmer images, datasets, database backups, virtual environments, or model artifacts.
- If a local file is ignored, verify that it is truly generated/private data before forcing it into Git.

## Database recovery

PostgreSQL with PostGIS is mandatory. Docker Desktop/WSL2 suitability and firmware virtualization are not yet confirmed, and a native installation is not currently detected. Select the local method before creating application tables. When configured, document the exact compatible PostgreSQL/PostGIS versions, database creation, migrations, backup, and restore commands here.

## Dataset and model recovery

- Keep a manifest for every dataset with source URL, version, access date, license/rights evidence, provenance, labels, and any restrictions.
- Do not commit raw dataset files. Re-download only after the rights audit is complete and retain the approved source/version details.
- Keep generated model artifacts outside Git. Record model version, training data manifest, evaluation results, and artifact location in the corresponding model card/release record.

## Demo data recovery

Demo fixtures should be reproducible and use fictional farmer identities and sample locations. Label simulated records explicitly. Distinguish simulated predictions and reviews from predictions made by the running model and reviews performed in the demo. Label fixture weather separately from live weather-derived risk assessments.
