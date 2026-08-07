#!/usr/bin/env bash
#
# One-time Droplet setup for the OkadaDrop backend.
#
# Copy this directory up first, then run it as root on the Droplet — it builds
# the .env from env.example, so the files have to be there already:
#   scp -r backend/deploy root@<droplet-ip>:/opt/okadadrop
#   ssh root@<droplet-ip> 'bash /opt/okadadrop/provision.sh'
#
# Safe to re-run: every step checks before it acts, and it will not overwrite an
# existing .env or regenerate secrets that already exist. Re-running after a
# change to this file is the intended way to apply it.
#
# What it leaves behind:
#   * docker + compose plugin
#   * a non-root `deploy` user in the docker group, holding the SSH key CI uses
#   * /opt/okadadrop — compose file, Caddyfile, .env with generated secrets
#   * a firewall allowing only SSH, HTTP and HTTPS
#   * a nightly database backup with 7-day retention
set -euo pipefail

APP_DIR=/opt/okadadrop
DEPLOY_USER=deploy

log() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m!!  %s\033[0m\n' "$*"; }

if [[ $EUID -ne 0 ]]; then
  echo "Run this as root on the Droplet." >&2
  exit 1
fi

# --- Packages ---------------------------------------------------------------
log "Installing base packages"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq ca-certificates curl gnupg ufw fail2ban unattended-upgrades

# --- Docker -----------------------------------------------------------------
if ! command -v docker >/dev/null 2>&1; then
  log "Installing Docker"
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
    | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  chmod a+r /etc/apt/keyrings/docker.gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -qq
  apt-get install -y -qq docker-ce docker-ce-cli containerd.io \
    docker-buildx-plugin docker-compose-plugin
  systemctl enable --now docker
else
  log "Docker already installed — skipping"
fi

# --- Swap -------------------------------------------------------------------
# A 4GB Droplet running Postgres, Redis and three Python processes has no
# headroom for a build or a traffic spike. Swap is the difference between a slow
# minute and the OOM killer taking out Postgres.
if ! swapon --show | grep -q '/swapfile'; then
  log "Creating a 2G swapfile"
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null
  swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  # Prefer reclaiming cache over swapping out a live process.
  sysctl -w vm.swappiness=10 >/dev/null
  grep -q '^vm.swappiness' /etc/sysctl.conf || echo 'vm.swappiness=10' >> /etc/sysctl.conf
else
  log "Swap already configured — skipping"
fi

# --- Deploy user ------------------------------------------------------------
if ! id -u "$DEPLOY_USER" >/dev/null 2>&1; then
  log "Creating the $DEPLOY_USER user"
  adduser --disabled-password --gecos "" "$DEPLOY_USER"
  usermod -aG docker "$DEPLOY_USER"
  install -d -m 700 -o "$DEPLOY_USER" -g "$DEPLOY_USER" "/home/$DEPLOY_USER/.ssh"
  # Seed with root's keys so you are not locked out; replace with the CI key.
  if [[ -f /root/.ssh/authorized_keys ]]; then
    install -m 600 -o "$DEPLOY_USER" -g "$DEPLOY_USER" \
      /root/.ssh/authorized_keys "/home/$DEPLOY_USER/.ssh/authorized_keys"
  fi
else
  log "User $DEPLOY_USER already exists — skipping"
fi

# --- Firewall ---------------------------------------------------------------
# Postgres (5432) and Redis (6379) are deliberately absent: the compose file
# publishes no ports for them, and nothing outside the box should reach them.
log "Configuring the firewall"
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable >/dev/null
ufw status verbose | sed 's/^/    /'

# --- Unattended security upgrades -------------------------------------------
log "Enabling unattended security upgrades"
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'EOF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
EOF
systemctl enable --now unattended-upgrades >/dev/null 2>&1 || true
systemctl enable --now fail2ban >/dev/null 2>&1 || true

# --- Application directory --------------------------------------------------
log "Preparing $APP_DIR"
install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$APP_DIR"
install -d -o "$DEPLOY_USER" -g "$DEPLOY_USER" "$APP_DIR/backups"
# The files land here over scp as root; hand them to the user that actually runs
# the stack, or `docker compose` as deploy cannot read its own compose file.
chown -R "$DEPLOY_USER:$DEPLOY_USER" "$APP_DIR"

# --- .env -------------------------------------------------------------------
# Generated once. Re-running provision.sh must never rewrite a populated one:
# JWT_SECRET changing signs out every user, and POSTGRES_PASSWORD changing
# orphans the existing data directory (Postgres only reads it on first
# initialisation).
#
# A zero-byte .env counts as absent, not as "already done". An earlier version
# of this script redirected sed's output straight here, so a failed sed left an
# empty file that every later run then skipped over — locking the box into a
# broken state that looked provisioned.
if [[ ! -s "$APP_DIR/.env" ]]; then
  if [[ ! -f "$APP_DIR/env.example" ]]; then
    echo "env.example is not in $APP_DIR." >&2
    echo "Copy the deploy directory up first:" >&2
    echo "  scp -r backend/deploy root@<droplet-ip>:$APP_DIR" >&2
    exit 1
  fi

  log "Generating $APP_DIR/.env with fresh secrets"
  PG_PASS="$(openssl rand -hex 24)"
  JWT="$(openssl rand -hex 32)"
  ADMIN_KEY="$(openssl rand -hex 32)"

  # Built in a temp file and moved into place only once sed has succeeded, so a
  # failure here leaves no .env at all rather than a half-written one.
  tmp_env="$(mktemp)"
  sed \
    -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${PG_PASS}|" \
    -e "s|^JWT_SECRET=.*|JWT_SECRET=${JWT}|" \
    -e "s|^ADMIN_API_KEY=.*|ADMIN_API_KEY=${ADMIN_KEY}|" \
    "$APP_DIR/env.example" > "$tmp_env"
  mv "$tmp_env" "$APP_DIR/.env"

  chown "$DEPLOY_USER:$DEPLOY_USER" "$APP_DIR/.env"
  chmod 600 "$APP_DIR/.env"

  echo
  echo "    Admin API key (X-Admin-Key for the admin console):"
  echo "      ${ADMIN_KEY}"
  echo "    Save it now — it is not printed again."
  echo
  warn "Still to fill in by hand in $APP_DIR/.env:"
  warn "  API_DOMAIN, ACME_EMAIL, SPACES_ACCESS_KEY_ID, SPACES_SECRET_ACCESS_KEY"
else
  log ".env already exists — leaving it untouched"
fi

# --- Nightly database backup ------------------------------------------------
# You chose a self-hosted Postgres, so backups are yours to own. This is the
# minimum that makes the choice survivable: a nightly dump kept for a week, and
# copied off the box if Spaces credentials are present.
log "Installing the nightly backup job"
install -m 755 -o root -g root "$APP_DIR/backup.sh" /usr/local/bin/okadadrop-backup 2>/dev/null || \
  warn "backup.sh not found in $APP_DIR — copy the deploy/ directory up first"
cat > /etc/cron.d/okadadrop-backup <<'EOF'
# Nightly database dump at 02:15 UTC.
15 2 * * * root /usr/local/bin/okadadrop-backup >> /var/log/okadadrop-backup.log 2>&1
EOF
chmod 644 /etc/cron.d/okadadrop-backup

log "Done."
cat <<EOF

Next:
  1. Fill in the blanks in $APP_DIR/.env (domain, ACME email, Spaces keys).
  2. Point an A record for your API domain at this Droplet's public IP, and
     wait for it to resolve — Caddy cannot get a certificate before it does.
  3. Add this Droplet's SSH key and host to the GitHub repository secrets, then
     push to master. CI builds the image and rolls the stack out.

  To start it by hand instead:
     cd $APP_DIR && docker compose -f docker-compose.prod.yml up -d
EOF
