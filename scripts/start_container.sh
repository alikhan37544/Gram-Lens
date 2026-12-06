#!/bin/sh
# One container, one origin: Uvicorn on loopback, Next public on :3000.
set -eu

alembic -c /app/alembic.ini upgrade head

# Keep the API alive if it exits. The container dies with Next instead, so a
# broken web build never leaves a half-serving Machine.
(
  while true; do
    uvicorn app.main:app --app-dir /app/apps/api --host 127.0.0.1 --port 8000 --workers 1
    status=$?
    echo "api exited with status ${status}; restarting in 2s" >&2
    sleep 2
  done
) &
api_supervisor=$!

i=0
while [ "$i" -lt 120 ]; do
  if curl -fsS http://127.0.0.1:8000/api/health >/dev/null 2>&1; then
    break
  fi
  i=$((i + 1))
  sleep 0.5
done
if [ "$i" -ge 120 ]; then
  echo "api did not become healthy within 60s" >&2
  kill "$api_supervisor" 2>/dev/null || true
  exit 1
fi

cd /app/web/apps/web
HOSTNAME=0.0.0.0 PORT=3000 node server.js &
web_pid=$!

term() {
  kill "$web_pid" "$api_supervisor" 2>/dev/null || true
  wait 2>/dev/null || true
  exit 0
}
trap term INT TERM

wait "$web_pid"
status=$?
kill "$api_supervisor" 2>/dev/null || true
exit "$status"
