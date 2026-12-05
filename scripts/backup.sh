#!/bin/sh
set -eu
docker compose exec -T backend python -m app.backups
