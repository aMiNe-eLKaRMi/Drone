#!/usr/bin/env bash
# A-02: daily backup of the production AppDrone database and uploaded files.
# Never deletes anything (no rotation): about 15 MB per day.
# Optional off-WSL copy: set APPDRONE_BACKUP_MIRROR (for example /mnt/d/AppDroneBackups)
# in ~/.config/appdrone/backup.env; it is not set by default.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DEST="$ROOT/PROJECT_FINALIZATION/backups/auto/$(date +%Y%m%d_%H%M%S)"
[ -f "$HOME/.config/appdrone/backup.env" ] && . "$HOME/.config/appdrone/backup.env"
mkdir -p "$DEST"
docker exec residia-db-1 sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' > "$DEST/prod_db.dump"
# Integrity: the archive must list its contents.
docker exec -i residia-db-1 pg_restore -l < "$DEST/prod_db.dump" > "$DEST/prod_db.toc"
[ "$(wc -l < "$DEST/prod_db.toc")" -gt 50 ] || { echo "backup TOC too small" >&2; exit 1; }
# Uploaded attachments (named volume of the api service). Archived again only
# when the file list (name, size, mtime) changed since the last archive.
LISTING=$(docker run --rm -v residia_uploads_data:/data:ro alpine:3.21 sh -c 'cd /data && find . -type f -exec stat -c "%n %s %Y" {} + | sort' | sha256sum | cut -d' ' -f1)
LAST="$ROOT/PROJECT_FINALIZATION/backups/auto/.uploads_listing"
if [ -f "$LAST" ] && [ "$(cut -d' ' -f1 "$LAST")" = "$LISTING" ]; then
  echo "unchanged since $(cut -d' ' -f2 "$LAST")" > "$DEST/uploads.UNCHANGED"
else
  docker run --rm -v residia_uploads_data:/data:ro -v "$DEST":/out alpine:3.21 tar -C /data -czf /out/uploads.tar.gz . \
    && echo "$LISTING $(basename "$DEST")" > "$LAST" \
    || echo "uploads volume not archived" > "$DEST/uploads.MISSING"
fi
( cd "$DEST" && sha256sum ./* > SHA256SUMS )
if [ -n "${APPDRONE_BACKUP_MIRROR:-}" ]; then
  mkdir -p "$APPDRONE_BACKUP_MIRROR" && cp -r "$DEST" "$APPDRONE_BACKUP_MIRROR/"
fi
echo "backup ok: $DEST"
