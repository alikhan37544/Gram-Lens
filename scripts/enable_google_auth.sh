#!/usr/bin/env bash
# Turn on invite-only Google sign-in on the deployed Fly app.
#
# Prerequisites (Google Cloud Console, once):
#   1. OAuth consent screen: External. Either add each tester under "Test users"
#      or click "Publish app" (openid/email/profile need no Google verification).
#   2. Credentials → Create credentials → OAuth client ID → Web application
#      Authorized redirect URI: https://<APP>.fly.dev/api/auth/google/callback
#
# Runs `fly secrets set` once with every value, so the API never restarts with
# AUTH_MODE=both and a missing client id (config validation would refuse it).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="${FLY_APP:-gramlens}"
FLYCTL="${FLYCTL:-$(command -v flyctl || echo "$HOME/.fly/bin/flyctl")}"

if [[ -z "${FLY_API_TOKEN:-}" && -f "$ROOT/secrets/fly.token" ]]; then
  FLY_API_TOKEN="$(tr -d '\n' < "$ROOT/secrets/fly.token")"
  export FLY_API_TOKEN
fi

echo "OAuth client type: Web application"
echo "Authorized redirect URI: https://${APP}.fly.dev/api/auth/google/callback"
echo "Authorized JavaScript origin: https://${APP}.fly.dev"
echo

read -r -p "GOOGLE_CLIENT_ID: " CLIENT_ID
read -r -s -p "GOOGLE_CLIENT_SECRET: " CLIENT_SECRET
echo
read -r -p "Allowed emails (comma-separated, include your own): " EMAILS
DEFAULT_OWNER="$(printf '%s' "$EMAILS" | cut -d, -f1 | tr -d ' ')"
read -r -p "Owner email (claims the existing owner account) [${DEFAULT_OWNER}]: " OWNER_EMAIL
OWNER_EMAIL="${OWNER_EMAIL:-$DEFAULT_OWNER}"

if [[ -z "$CLIENT_ID" || -z "$CLIENT_SECRET" || -z "$EMAILS" ]]; then
  echo "Client ID, client secret and at least one email are required." >&2
  exit 1
fi

"$FLYCTL" secrets set -a "$APP" \
  AUTH_MODE=both \
  "GOOGLE_CLIENT_ID=$CLIENT_ID" \
  "GOOGLE_CLIENT_SECRET=$CLIENT_SECRET" \
  "GOOGLE_ALLOWED_EMAILS=$EMAILS" \
  "OWNER_EMAIL=$OWNER_EMAIL"

echo "Waiting for the app to restart with the new secrets..."
CONFIG="$(mktemp)"
trap 'rm -f "$CONFIG"' EXIT
for _ in $(seq 1 30); do
  if curl -fsS -m 10 "https://${APP}.fly.dev/api/auth/config" > "$CONFIG" 2>/dev/null; then
    break
  fi
  sleep 3
done
cat "$CONFIG"
echo
python3 - "$CONFIG" <<'PY'
import json, sys
cfg = json.load(open(sys.argv[1]))
if not cfg.get("google_enabled"):
    sys.exit("google_enabled is still false; check the Fly secrets and `fly logs`")
print("Google sign-in enabled. Password login remains available for the owner.")
PY
