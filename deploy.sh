#!/usr/bin/env bash
set -euo pipefail
APP_DIR="${APP_DIR:-/opt/interview-summary}"
APP_PORT="${APP_PORT:-8030}"
IMAGE="${IMAGE:-ghcr.io/yt-huang/interview-summary:latest}"

sudo mkdir -p "$APP_DIR"
sudo chown "$USER:$USER" "$APP_DIR"
cd "$APP_DIR"

if [ ! -f .env ]; then
  ADMIN_PASS="$(python3 - <<'PY'
import secrets
print(secrets.token_urlsafe(18))
PY
)"
  cat > .env <<ENV
ADMIN_USERNAME=admin@cpaas.io
ADMIN_PASSWORD=${ADMIN_PASS}
ENV
  chmod 600 .env
fi

get_container_env() {
  local name="$1" key="$2"
  sudo docker inspect "$name" --format '{{range .Config.Env}}{{println .}}{{end}}' 2>/dev/null | awk -F= -v k="$key" '$1==k {sub("^[^=]*=", ""); print; exit}'
}
ensure_env() {
  local key="$1" value="$2"
  if ! grep -q "^${key}=" .env; then printf '%s=%s\n' "$key" "$value" >> .env; fi
}

EXISTING_DB_NAME="$(get_container_env mysql-lt MYSQL_DATABASE || true)"
EXISTING_DB_USER="$(get_container_env mysql-lt MYSQL_USER || true)"
EXISTING_DB_PASSWORD="$(get_container_env mysql-lt MYSQL_PASSWORD || true)"
ensure_env DB_HOST "host.docker.internal"
ensure_env DB_PORT "3306"
ensure_env DB_NAME "${EXISTING_DB_NAME:-learning_tracker}"
ensure_env DB_USER "${EXISTING_DB_USER:-lt_user}"
ensure_env DB_PASSWORD "${EXISTING_DB_PASSWORD:-}"

cat > docker-compose.yml <<COMPOSE
services:
  interview-summary:
    image: ${IMAGE}
    container_name: interview-summary
    restart: unless-stopped
    extra_hosts:
      - "host.docker.internal:host-gateway"
    ports:
      - "${APP_PORT}:8030"
    environment:
      PORT: "8030"
      MYSQL_HOST: \${DB_HOST:-host.docker.internal}
      MYSQL_PORT: \${DB_PORT:-3306}
      MYSQL_DB: \${DB_NAME:-learning_tracker}
      MYSQL_USER: \${DB_USER:-lt_user}
      MYSQL_PASS: \${DB_PASSWORD}
      ADMIN_USERNAME: \${ADMIN_USERNAME:-admin@cpaas.io}
      ADMIN_PASSWORD: \${ADMIN_PASSWORD}
COMPOSE

sudo docker compose pull
sudo docker rm -f interview-summary 2>/dev/null || true
sudo docker compose up -d
sudo docker image prune -f
sudo docker compose ps
