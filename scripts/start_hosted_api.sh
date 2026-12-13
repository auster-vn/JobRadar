#!/usr/bin/env bash
set -euo pipefail

if [[ -n "${RENDER_GIT_COMMIT:-}" ]]; then
  export SOURCE_REVISION="$RENDER_GIT_COMMIT"
  export ENABLE_PUBLISHED_REPORTS="${ENABLE_PUBLISHED_REPORTS:-true}"
  export ENABLE_PILOT_MEASUREMENTS="${ENABLE_PILOT_MEASUREMENTS:-true}"
  export ENABLE_PROFILE_EMBEDDING="${ENABLE_PROFILE_EMBEDDING:-false}"
fi
alembic upgrade head
exec uvicorn api.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-proxy-headers
