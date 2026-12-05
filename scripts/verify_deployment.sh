#!/bin/sh
set -eu
docker compose ps
docker compose exec -T backend alembic current
docker compose exec -T backend python -c "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/api/v1/health').read().decode())"
docker compose exec -T backend python -m pytest -q tests/test_engine.py tests/test_workbooks.py
