#!/usr/bin/env bash
set -euo pipefail

if [[ -n "${RENDER_GIT_COMMIT:-}" ]]; then export SOURCE_REVISION="$RENDER_GIT_COMMIT"; fi
alembic upgrade head
exec uvicorn api.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-proxy-headers
