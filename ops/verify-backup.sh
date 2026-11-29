#!/bin/sh
set -eu

backup_dir="${1:-}"
if [ -z "$backup_dir" ] || [ ! -d "$backup_dir" ]; then
    echo "Usage: verify-backup.sh /backups/YYYYMMDDTHHMMSSZ" >&2
    exit 2
fi
if [ -z "${BACKUP_ENCRYPTION_PASSWORD:-}" ]; then
    echo "BACKUP_ENCRYPTION_PASSWORD is required." >&2
    exit 2
fi

(cd "$backup_dir" && sha256sum -c SHA256SUMS)
openssl enc -d -aes-256-cbc -pbkdf2 -pass env:BACKUP_ENCRYPTION_PASSWORD \
    -in "$backup_dir/database.sql.gz.enc" | gzip -t
openssl enc -d -aes-256-cbc -pbkdf2 -pass env:BACKUP_ENCRYPTION_PASSWORD \
    -in "$backup_dir/media.tar.gz.enc" | tar -tzf - >/dev/null
echo "Backup integrity verified: $backup_dir"
