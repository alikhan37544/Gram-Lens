#!/usr/bin/env bash
# Add one or more tester emails to the app allowlist and remind about Google's
# Test users list (the OAuth consent screen is in "Testing" mode, so Google
# only lets listed test users authorize).
#
# Usage: scripts/add_tester.sh friend1@example.com [friend2@example.com ...]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="${FLY_APP:-gramlens}"
FLYCTL="${FLYCTL:-$(command -v flyctl || echo "$HOME/.fly/bin/flyctl")}"
FILE="$ROOT/secrets/google-allowed-emails.txt"

if [[ "$#" -lt 1 ]]; then
  echo "Usage: scripts/add_tester.sh <email> [<email> ...]" >&2
  exit 1
fi
if [[ ! -f "$FILE" ]]; then
  echo "Missing $FILE. Add tester emails there (one per line) or rerun scripts/enable_google_auth.sh." >&2
  exit 1
fi

for email in "$@"; do
  email="$(printf '%s' "$email" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')"
  if [[ "$email" != *@*.* ]]; then
    echo "Not an email: $email" >&2
    exit 1
  fi
  if ! grep -qxF "$email" "$FILE"; then
    printf '%s\n' "$email" >> "$FILE"
  fi
done
chmod 600 "$FILE"

ALLOWED="$(paste -sd, "$FILE")"
if [[ -z "${FLY_API_TOKEN:-}" && -f "$ROOT/secrets/fly.token" ]]; then
  FLY_API_TOKEN="$(tr -d '\n' < "$ROOT/secrets/fly.token")"
  export FLY_API_TOKEN
fi
# --detach avoids blocking on the machine health check while Fly rolls the app.
"$FLYCTL" secrets set --detach -a "$APP" "GOOGLE_ALLOWED_EMAILS=$ALLOWED"

echo
echo "App allowlist: $ALLOWED"
echo "One more step in Google (Testing mode): add the same address under"
echo "  https://console.cloud.google.com/auth/audience  →  Test users  →  Add users"
echo "until the consent screen is published."
