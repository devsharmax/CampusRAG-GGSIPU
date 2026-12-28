#!/bin/sh
set -eu
umask 077
dir="runtime/backups/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$dir"
docker compose exec -T db pg_dump -U campus -Fc campus > "$dir/catalog.dump"
docker compose exec -T api sh -ec 'cd "$CAMPUS_HOME"; if test -d blobs; then tar -cf - blobs; else tar -cf - --files-from /dev/null; fi' > "$dir/blobs.tar"
(cd "$dir"; sha256sum catalog.dump blobs.tar > SHA256SUMS)
echo "$dir"
