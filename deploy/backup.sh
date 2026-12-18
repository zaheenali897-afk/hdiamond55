#!/usr/bin/env bash
# Nightly backup (database + uploaded images). Example cron (as the app user):
#   15 2 * * * /srv/hdiamond/app/deploy/backup.sh >> /var/log/hdiamond/backup.log 2>&1
set -euo pipefail
APP_DIR="${APP_DIR:-/srv/hdiamond/app}"
VENV="${VENV:-/srv/hdiamond/venv}"
DEST="${BACKUP_DIR:-/srv/hdiamond/backups}"
KEEP_DAYS="${KEEP_DAYS:-30}"
STAMP="$(date +%Y%m%d-%H%M%S)"
mkdir -p "$DEST"
cd "$APP_DIR"
set -a; [ -f .env ] && . ./.env; set +a
# 1) Portable JSON copy of everything (works with SQLite and PostgreSQL)
"$VENV/bin/python" manage.py backup_data --output "$DEST"   # creates $DEST/<date_time>/
# 2) Native PostgreSQL dump as well, when PostgreSQL is used
if [ -n "${DATABASE_URL:-}" ]; then
    pg_dump -Fc --no-owner "$DATABASE_URL" > "$DEST/postgres-$STAMP.pgdump"
elif [ "${DATABASE_ENGINE:-sqlite}" = "postgresql" ]; then
    PGPASSWORD="${DB_PASSWORD:-}" pg_dump -h "${DB_HOST:-localhost}" -p "${DB_PORT:-5432}" -U "$DB_USER" -Fc "$DB_NAME" > "$DEST/postgres-$STAMP.pgdump"
fi
# 3) Remove old backups
find "$DEST" -mindepth 1 -maxdepth 1 -mtime +"$KEEP_DAYS" -exec rm -rf {} +
echo "Backup finished ($STAMP) in $DEST"
