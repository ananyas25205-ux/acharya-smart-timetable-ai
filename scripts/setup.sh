#!/bin/sh
set -eu
if [ ! -f .env ]; then
  umask 077
  cp .env.example .env
  password=$(openssl rand -hex 32)
  sed -i "s/^POSTGRES_PASSWORD=$/POSTGRES_PASSWORD=$password/" .env
fi
docker compose up -d --build --wait
docker compose exec -T backend alembic current
