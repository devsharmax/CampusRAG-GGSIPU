#!/bin/sh
# Always use a new scratch database. Never replace the active catalog.
set -eu
dir="${1:?Pass backup directory}"
(cd "$dir"; sha256sum -c SHA256SUMS; tar -tf blobs.tar >/dev/null)
name="check_$(date +%s)_$$"
docker compose exec -T db createdb -U campus "$name"
trap 'docker compose exec -T db dropdb -U campus "$name"' EXIT
docker compose exec -T db pg_restore -U campus -d "$name" --exit-on-error < "$dir/catalog.dump"
docker compose exec -T db psql -U campus -d "$name" -v ON_ERROR_STOP=1 -c 'SELECT count(*) AS restored_records FROM records'
