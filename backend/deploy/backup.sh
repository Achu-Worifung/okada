#!/usr/bin/env bash
#
# Nightly Postgres dump for the OkadaDrop Droplet. Installed to
# /usr/local/bin/okadadrop-backup by provision.sh and run from /etc/cron.d.
#
# Keeps seven days locally and, when Spaces credentials are in .env, copies each
# dump off the box. Local-only backups do not survive the failure they exist
# for — losing the Droplet loses them too — so the upload is the point, and the
# local copy is just what makes a same-day restore fast.
set -euo pipefail

APP_DIR=/opt/okadadrop
BACKUP_DIR="$APP_DIR/backups"
COMPOSE_FILE="$APP_DIR/docker-compose.prod.yml"
RETAIN_DAYS=7

cd "$APP_DIR"

# shellcheck disable=SC1091  # generated at provision time, not in git
set -a; source "$APP_DIR/.env"; set +a

STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
DUMP="$BACKUP_DIR/soma-${STAMP}.sql.gz"

mkdir -p "$BACKUP_DIR"

echo "[$(date -uIs)] dumping to ${DUMP}"
# -Fc would be smaller and restore selectively, but a plain gzipped dump can be
# read by anything, including a psql on a laptop during an incident.
docker compose -f "$COMPOSE_FILE" exec -T postgres \
  pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" \
  | gzip -9 > "$DUMP"

# A dump that failed halfway still leaves a file behind. Refuse to treat a
# suspiciously small one as a backup — an empty archive is worse than none,
# because it looks like success.
size=$(stat -c %s "$DUMP")
if (( size < 1024 )); then
  echo "[$(date -uIs)] dump is only ${size} bytes — treating as failed" >&2
  rm -f "$DUMP"
  exit 1
fi

echo "[$(date -uIs)] wrote ${size} bytes"

# --- Copy off the box -------------------------------------------------------
if [[ -n "${SPACES_ACCESS_KEY_ID:-}" && -n "${SPACES_SECRET_ACCESS_KEY:-}" ]]; then
  echo "[$(date -uIs)] uploading to s3://${SPACES_BUCKET}/backups/"
  docker run --rm \
    -e AWS_ACCESS_KEY_ID="$SPACES_ACCESS_KEY_ID" \
    -e AWS_SECRET_ACCESS_KEY="$SPACES_SECRET_ACCESS_KEY" \
    -e AWS_DEFAULT_REGION="${SPACES_REGION:-fra1}" \
    -v "$BACKUP_DIR:/backups:ro" \
    amazon/aws-cli:latest \
    s3 cp "/backups/$(basename "$DUMP")" \
      "s3://${SPACES_BUCKET}/backups/$(basename "$DUMP")" \
      --endpoint-url "$SPACES_ENDPOINT_URL" \
    && echo "[$(date -uIs)] uploaded" \
    || echo "[$(date -uIs)] upload FAILED — local copy retained" >&2
else
  echo "[$(date -uIs)] no Spaces credentials — local copy only" >&2
fi

# --- Retention --------------------------------------------------------------
# Local only. Copies in Spaces are left alone; set a bucket lifecycle rule if
# you want them expired, so retention is not silently enforced from the very
# box that might be the thing that failed.
find "$BACKUP_DIR" -name 'soma-*.sql.gz' -mtime "+${RETAIN_DAYS}" -delete
echo "[$(date -uIs)] done"
