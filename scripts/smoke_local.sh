#!/usr/bin/env bash
# Local end-to-end smoke test: starts the API on :8010, logs in with the local
# APP_PASSWORD from .env, creates a demo meal, and reads it back.
# Never prints secrets or provider keys.
set -euo pipefail

cd "$(dirname "$0")/.."
PORT="${PORT:-8010}"
BASE="http://127.0.0.1:${PORT}/api"
TMP="$(mktemp -d)"
COOKIES="$TMP/cookies.txt"
LOG="$TMP/api.log"
API_PID=""

cleanup() {
  if [[ -n "$API_PID" ]] && kill -0 "$API_PID" 2>/dev/null; then
    kill "$API_PID" 2>/dev/null || true
    wait "$API_PID" 2>/dev/null || true
  fi
  rm -rf "$TMP"
}
trap cleanup EXIT

if [[ ! -f .env ]]; then
  echo "missing .env (copy .env.example and set local auth)" >&2
  exit 1
fi

PASSWORD="$(awk -F= '/^APP_PASSWORD=/{print substr($0, index($0,"=")+1); exit}' .env)"
if [[ -z "$PASSWORD" ]]; then
  echo "APP_PASSWORD is empty; set a local password in .env" >&2
  exit 1
fi

uv run uvicorn app.main:app --app-dir apps/api --host 127.0.0.1 --port "$PORT" >"$LOG" 2>&1 &
API_PID=$!

for _ in $(seq 1 60); do
  if curl -fsS "$BASE/health" >/dev/null 2>&1; then
    break
  fi
  if ! kill -0 "$API_PID" 2>/dev/null; then
    echo "API exited during startup:" >&2
    tail -40 "$LOG" >&2
    exit 1
  fi
  sleep 0.5
done

curl -fsS "$BASE/health" >/dev/null

CSRF="$(curl -fsS -c "$COOKIES" "$BASE/auth/csrf" | python3 -c 'import json,sys; print(json.load(sys.stdin)["csrf_token"])')"
LOGIN="$(python3 - "$PASSWORD" <<'PY'
import json, sys
print(json.dumps({"password": sys.argv[1]}))
PY
)"
curl -fsS -b "$COOKIES" -c "$COOKIES" \
  -H "Content-Type: application/json" \
  -H "X-CSRF-Token: $CSRF" \
  -d "$LOGIN" "$BASE/auth/login" >/dev/null

MEAL="$(curl -fsS -b "$COOKIES" -X POST -H "X-CSRF-Token: $CSRF" "$BASE/meals/demo")"
MEAL_ID="$(printf '%s' "$MEAL" | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
TOTALS="$(curl -fsS -b "$COOKIES" "$BASE/meals/$MEAL_ID" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d["status"], len(d["items"]), d["totals"]["kcal"])')"
TODAY="$(curl -fsS -b "$COOKIES" "$BASE/meals/today" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d["meals"]), d["totals"]["kcal"])')"

echo "health: ok"
echo "demo meal: $TOTALS"
echo "today: $TODAY"
echo "local smoke OK"
