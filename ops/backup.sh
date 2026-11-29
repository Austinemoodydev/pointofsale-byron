#!/bin/sh
set -eu

BACKUP_ROOT="${BACKUP_ROOT:-/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
INTERVAL_SECONDS="${BACKUP_INTERVAL_SECONDS:-86400}"

if [ "$BACKUP_ROOT" != "/backups" ]; then
    echo "BACKUP_ROOT must be the dedicated /backups volume." >&2
    exit 1
fi

require_value() {
    eval "value=\${$1:-}"
    if [ -z "$value" ]; then
        echo "Required backup setting $1 is missing." >&2
        exit 1
    fi
}

for setting in DB_HOST DB_PORT DB_NAME DB_USER DB_PASSWORD BACKUP_ENCRYPTION_PASSWORD; do
    require_value "$setting"
done

run_backup() {
    timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
    target="$BACKUP_ROOT/$timestamp"
    temp="$BACKUP_ROOT/.partial-$timestamp"
    mkdir -p "$temp" "$BACKUP_ROOT"
    trap 'rm -rf "$temp"' EXIT INT TERM

    MYSQL_PWD="$DB_PASSWORD" mysqldump \
        --host="$DB_HOST" --port="$DB_PORT" --user="$DB_USER" \
        --single-transaction --quick --routines --triggers --events \
        "$DB_NAME" \
        | gzip -9 \
        | openssl enc -aes-256-cbc -salt -pbkdf2 \
            -pass env:BACKUP_ENCRYPTION_PASSWORD \
            -out "$temp/database.sql.gz.enc"

    tar -C /app -czf - media 2>/dev/null \
        | openssl enc -aes-256-cbc -salt -pbkdf2 \
            -pass env:BACKUP_ENCRYPTION_PASSWORD \
            -out "$temp/media.tar.gz.enc"

    (cd "$temp" && sha256sum database.sql.gz.enc media.tar.gz.enc > SHA256SUMS)
    printf '%s\n' "$timestamp" > "$temp/created-at"
    mv "$temp" "$target"
    printf '%s\n' "$timestamp" > "$BACKUP_ROOT/last-success"
    find "$BACKUP_ROOT" -mindepth 1 -maxdepth 1 -type d -mtime "+$RETENTION_DAYS" -exec rm -rf {} \;
    trap - EXIT INT TERM
    echo "Encrypted backup completed: $target"
}

if [ "${1:-}" = "--loop" ]; then
    while true; do
        run_backup
        sleep "$INTERVAL_SECONDS"
    done
else
    run_backup
fi
