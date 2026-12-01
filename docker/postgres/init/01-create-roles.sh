#!/bin/sh
set -eu

psql \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=migration_password="$EF_MIGRATION_PASSWORD" \
  --set=app_password="$EF_APP_PASSWORD" \
  --file=/docker-entrypoint-initdb.d/02-create-roles.sql
