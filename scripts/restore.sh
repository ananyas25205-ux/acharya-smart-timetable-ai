#!/bin/sh
set -eu
test "$#" -eq 2 || { echo "Usage: sh scripts/restore.sh /var/backups/acharya/file.dump empty_target_database" >&2; exit 2; }
docker compose exec -T backend python -m app.scripts.restore "$1" "$2"
