#!/bin/sh
# Run in a fresh clone on a disposable Linux host.
set -eu
test ! -e .env || { echo "A clean clone is required"; exit 1; }
umask 077
cp .env.example .env
key=$(openssl rand -hex 32)
sed -i "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$key/" .env
export HTTP_PORT=18083
docker compose up --build -d --wait
docker compose exec -T backend python -m app.scripts.seed_demo
docker compose exec -T backend python -m pytest -q tests/test_engine.py tests/test_workbooks.py
docker compose restart backend worker db
docker compose up -d --wait
docker compose exec -T backend python -c "from app.db import engine,rows; c=engine.connect(); assert len(rows(c,'sections'))==4; print('Persistent sections: 4')"
