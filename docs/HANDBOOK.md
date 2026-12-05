# Operator and deployment handbook

## Configure a semester

Sign in with an administrator account. Open the semester setup checklist. Set the institution name, department and IANA time zone. Create an active semester, enter its first instructional day and its final examination or administrative ending date. Set a confirmed last teaching day or a teaching cutoff. The academic semester screen can propose a last day from the available calendar. Confirming it is a separate action.

Create sections with stable IDs and actual strengths. Sections may use different semester numbers. Create subject master records, then teaching requirements per section. Enter total minutes from the academic scheme. A target must be divisible by its session duration. Allocate eligible faculty, including simultaneously required team teachers. Configure rooms, equipment and optional laboratory partitions. Batches from different partitions and elective groups are treated conservatively as overlapping. Full-section classes reserve every batch. To share faculty, allocate the same faculty ID across sections.

## Calendar and availability

Configure a weekday rule for every working weekday. Monday is 0. Alternate-week rules require a matching reference date. Specify a timing template with ordered, nonoverlapping teaching intervals and breaks. A long lab must exactly span consecutive teaching periods. Each date override identifies its affected sections, timetable weekday and timing template. An approved blocking event continues to constrain an override.

Enter events on the calendar or its dedicated management pages. A partial-day examination blocks only overlapping intervals on its listed dates. Choose explicit affected sections, faculty or rooms. ALL means every section. Faculty leave, room closures and external reservations use the same scoped event engine. Draft events are visible for review. Change approval to Approved to make a blocking event affect scheduling.

## Excel imports

Download an individual or master workbook from the import center. Preserve the header row and template version. Instructions and Field_Guide list field types and enumerations. Use ISO dates or native Excel date cells, 24-hour times and semicolon-separated resource IDs. A blank optional field clears the corresponding value during a full-row update. Choose Add, Update or Add and update, upload the workbook, read the preview and confirm it. The backend validates workbook shape, formula and size limits, stable IDs, references and database rules. Confirmation reruns writes in one transaction. Download the error report when a row fails. Reconfirming the same import is idempotent.

## Generate and publish

Choose a normal week, a date-wise semester or an adjusted template. The weekly view uses a reference Monday and recurring restrictions. Dated modes enforce real teaching dates, calendar events and semester targets. Adjusted scheduling uses the weekly pattern as a preference and identifies off-pattern recovery sessions. The worker saves the snapshot, solver status, metrics and results. Compare runs share the same data and settings. Review the draft, validate it against live records and inspect any coverage shortage. Publish only after review.

In the editor, choose an entry, change its room, day, start time or faculty, and save a validated revision. Lock entries that must remain fixed. Mark completed teaching explicitly. After recording leave or a closure, inspect the calendar impact in Recovery classes and generate a recovery draft. Review the proposed changes, locked-session conflicts and current constraints before publishing. Re-publishing an older version validates it against current data. History persists across application restarts.

## Reports and integrations

Filter a revision by section, faculty or room, then export a landscape PDF, Excel workbook or dated ICS calendar. ICS import enters a draft review queue. For Google integration, enable the Google Calendar API in the institution’s own Google Cloud project, create an OAuth web client and register the exact HTTPS callback /api/v1/integrations/google/callback. Set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REDIRECT_URI, GOOGLE_CALENDAR_ENABLED and a private Fernet TOKEN_ENCRYPTION_KEY. Generate the encryption key with:

```sh
docker compose exec -T backend python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Store the key in the deployment secret store. Restart the API after changing configuration. Connect an authorized account, choose an owned calendar, preview imported events or explicitly sync a published dated timetable. Imports require review and approval. Revoke access in Google account settings when retiring a deployment.

## Deployment and authentication

Keep PostgreSQL on the private data network. Only Nginx binds a loopback host port. Terminate TLS with the college’s approved reverse proxy, forwarding requests to port 8080. Set APP_ENV=production for Secure cookies and use HTTPS for sign-in. A native development .env belongs to the local development installation. Create a separate production .env. Use an independent strong database password and restricted service accounts. The API stores Argon2id hashes and expiring opaque sessions. Cookie-authenticated writes require the CSRF token from /auth/me. Password changes revoke the administrator’s sessions. Review sign-in and write history in Audit logs.

Set DATABASE_URL for an external PostgreSQL server using the postgresql+psycopg scheme. Attach the worker, migrate service and backend to a network that can reach that server and require certificate verification in its connection parameters. Keep the credentials and backups outside Git. Never publish the database port to the Internet.

## Backup, restore and migration

The app image includes PostgreSQL 17 client tools. Backup archives are private, timestamped, checksum-verified custom-format dumps. Enable manual UI backups with BACKUP_ENABLED=true, and configure retention in BACKUP_RETENTION_DAYS. The Compose backup volume mounts at /var/backups/acharya. Back it up to separate access-controlled off-server storage.

```sh
sh scripts/backup.sh
docker compose exec db createdb -U acharya acharya_restore
sh scripts/restore.sh /var/backups/acharya/ARCHIVE.dump acharya_restore
```

Replace ARCHIVE.dump with the generated filename and adapt the database role to your configuration. Keep its .sha256 sidecar beside it. The restore command requires a separate, empty target database and runs pg_restore in a single transaction. A cron entry can run `cd /srv/acharya-smart-timetable-ai && sh scripts/backup.sh` at the institution’s chosen time. Monitor exit status and available disk space.

For server migration, coordinate a write freeze, back up the original, restore to the target, apply Alembic migrations, verify table counts, relationships and generation, then switch DATABASE_URL and restart. Discard restored sessions and Google authorizations before using new production credentials. Keep the original database intact until acceptance. Roll back by restoring the last verified archive or repointing the previous release to its original database under a write freeze.

## Troubleshooting

- A queued job needs a running worker. Inspect `docker compose logs worker`. A restarted worker recovers interrupted jobs.
- A precheck naming a requirement usually means a missing allocation, short continuous block, equipment mismatch or insufficient eligible dates.
- A native UNKNOWN solver status can mean the time budget expired before finding a solution. Increase the budget or reduce unnecessary candidate choices.
- A locked future class blocked by new leave requires an administrator to resolve the lock and review a new draft.
- Secure cookies require HTTPS in production. Native development uses the loopback development profile.
- The health endpoint checks the database migration table. Check `docker compose logs migrate` if it fails.

## Handover checklist

Verify clean clone startup, a native PostgreSQL restore, administrator rotation, actual academic inputs and agreed hard constraints. Review synthetic performance results against the college’s peak workload. Supply the approved emblem, test the institution’s OAuth credentials, configure its HTTPS domain, confirm off-server backup access and schedule a restore drill. Record departmental acceptance and software ownership before issuing a production release.
