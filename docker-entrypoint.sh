#!/usr/bin/env sh
set -eu

mkdir -p /app/data

if [ "${CYBERRANGE_SEED:-1}" = "1" ]; then
  echo "[entrypoint] Seeding/updating default CyberRange data..."
  python seed_data.py
fi

echo "[entrypoint] Starting CyberRange on 0.0.0.0:8000..."
exec python backend/main.py
