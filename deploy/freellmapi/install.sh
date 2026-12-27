#!/usr/bin/env bash
# Idempotent FreeLLMAPI install/update for OCI (/opt/opsroom-freellmapi).
# Usage on OCI: sudo? no - run as opc (has docker access):
#   bash deploy/freellmapi/install.sh
# Never prints ENCRYPTION_KEY. Never touches other containers.
set -euo pipefail

DIR="${FREELLMAPI_DIR:-/opt/opsroom-freellmapi}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$DIR"
install -m 644 "$HERE/docker-compose.yml" "$DIR/docker-compose.yml"
[ -f "$HERE/README.md" ] && install -m 644 "$HERE/README.md" "$DIR/README.md"

if [ ! -f "$DIR/.env" ]; then
    umask 077
    {
        printf 'ENCRYPTION_KEY=%s\n' "$(openssl rand -hex 32)"
        printf 'PORT=3001\n'
        printf 'HOST_BIND=127.0.0.1\n'
    } > "$DIR/.env"
fi
chmod 600 "$DIR/.env"

cd "$DIR"
docker compose pull
docker compose up -d
docker compose ps
echo "FreeLLMAPI is loopback-only on 127.0.0.1:3001. Open it with: ssh -N -L 3001:127.0.0.1:3001 oci"
