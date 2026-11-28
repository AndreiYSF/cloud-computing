#!/bin/sh
# App Service startup command (see infra/modules/appservice.bicep).
# Runs migrations from inside the VNet, then starts the API.
set -e

# Serverless SQL may be paused; the first connection wakes it up, so retry
for attempt in 1 2 3 4 5 6; do
  if python -m alembic upgrade head; then
    break
  fi
  echo "Migration attempt $attempt failed, retrying in 20s"
  [ "$attempt" -eq 6 ] && exit 1
  sleep 20
done

exec gunicorn app.main:app \
  --worker-class uvicorn.workers.UvicornWorker \
  --workers 2 \
  --bind "0.0.0.0:${PORT:-8000}" \
  --timeout 120 \
  --access-logfile -
