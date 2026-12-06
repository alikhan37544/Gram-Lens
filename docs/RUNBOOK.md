# Runbook

**Status:** current commands for the Phase 1 scaffold. The API and PWA run locally; the Android client is in progress.

---

## 1. Local bootstrap (after scaffold)

```bash
cp .env.example .env
chmod 600 .env
# set DEEPINFRA_API_KEY, SESSION_SECRET, APP_PASSWORD (or APP_PASSWORD_HASH)
# leave VLM_FALLBACK_CHAIN=none, ALLOW_FALLBACKS=false, ALLOW_OPENCODE_GO=false
# optional: MIMO_API_KEY / OPENCODE_GO_API_KEY
# optional: enable fallbacks only after consent
make migrate
make seed
make dev
```

The API loads root `.env`, then `apps/api/.env` (later wins), or only `ENV_FILE` when set.

Never commit `.env`. `.env` must be mode `600`. Run `gitleaks detect`/`trufflehog` before the initial commit and in CI.

---

## 2. Database migrations

- Alembic owns `alembic_version`; the app also records `app_meta.schema_version`.
- `make migrate` applies migrations.
- Back up `app.db` before destructive migrations.
- Test migrations on a copy of production; never run ad hoc SQL on the volume.

---

## 3. Data seed

```bash
make data                         # build data/nutrition.db from data/public
python scripts/import_usda.py --help  # optional USDA CSV import
make seed                         # create the local user/profile/kitchenware
```

Build output: `data/nutrition.db` plus an internal `manifest` table with input hashes/counts. `data/nutrition.db` is gitignored; the public seed values are approximate curations, not USDA/INDB records. Private INDB/IFCT stays in `data/private/` and is never committed.

---

## 4. Deploy

- Web: Vercel; rewrite `/api/*` to the Fly API.
- API: Fly.io, one Uvicorn worker, `min_machines_running=1`, `auto_stop_machines=false`.
- Volume `/data` for `app.db` and photos; `nutrition.db` baked or downloaded from R2.
- Secrets: `fly secrets set ...`; never commit.
- Health check: `/api/health` returns `{"status":"ok"}` only.
- Smoke: `make smoke-providers` (tiny requests; no secrets printed).

---

## 5. Backup and restore (Phase 2 — not implemented)

Phase 1 has **no automated backup**. Export before destructive maintenance. When backups are added:

- Stream `app.db` to object storage; snapshot `nutrition.db` and photos.
- Run a weekly restore drill (`PRAGMA integrity_check`, row counts, open a photo).
- Deletion is a hard delete in Phase 1; a future backup policy must state its retention and purge window.

---

## 6. Temporary LAN testing

Trusted Wi-Fi only; never port-forward this.

```bash
# API on all interfaces (single worker)
uv run uvicorn app.main:app --app-dir apps/api --host 0.0.0.0 --port 8000

# Production PWA on all interfaces
pnpm --filter @gramlens/web build
pnpm --filter @gramlens/web exec next start -H 0.0.0.0 -p 3000

# Physical Android over USB: map phone localhost to the PC API
adb reverse tcp:8000 tcp:8000
# App → Change server → http://localhost:8000/api
```

Find the PC address with `ip -4 -o addr show scope global`. Test from the phone with
`curl http://<PC_LAN_IP>:8000/api/health` and open `http://<PC_LAN_IP>:3000/login`.
The release Android build only allows cleartext for `localhost`/`10.0.2.2`; a LAN URL needs
an HTTPS tunnel or a deliberate network-security exception. Stop with the PIDs or Ctrl-C.

---

## 7. Key rotation

1. Create a new key in the provider dashboard.
2. Update `.env`/Fly secret.
3. Run `make smoke-providers`.
4. Revoke the old key.
5. Confirm logs do not contain either key.

Rotate immediately if a key appears in a transcript, screenshot, commit, or log/error event.

---

## 8. Provider outage / fallback

1. Check provider status and `/api/admin/health`.
2. If DeepInfra is down: retry once; if `ALLOW_FALLBACKS=true`, MiMo → OpenCode Go.
3. If all fail: return a partial draft with photos and manual entry; do not lose the upload.
4. If fallback rate >5% for a day, open an incident and re-check primary.
5. OpenCode Go: stop using it if the ZDR agreement/terms change or allowance is exhausted.
6. Never silently route public traffic to coding-agent subscriptions.

---

## 9. Cost cap / unexpected bill

1. Check `llm_calls` by provider/day; look for missing `max_tokens`, image blowups, retry loops, or fallback storms.
2. Lower `DAILY_COST_CAP_USD`/`MONTHLY_COST_CAP_USD`; disable fallbacks; disable web.
3. Verify `max_tokens` is set on every call.
4. Add a regression test for the offending path.

---

## 10. Delete/export incident

- `DELETE /api/meals/{id}` must cascade: photos, items, llm_calls, grounding_traces, corrections, jobs; personal cache learned only if opted in.
- `DELETE /api/me` must delete profile, kitchenware, meals, items, traces, personal foods, sessions, and photos.
- Export must include a manifest, meals/items/corrections, and optional photos.
- Test deletion across app DB, photo volume, and backup expiry; document residual backup retention.

---

## 11. Incident checklist

- [ ] Request ID / meal ID captured.
- [ ] Provider/model/attempt known.
- [ ] No secrets in logs/tickets.
- [ ] User data minimized in screenshots.
- [ ] Mitigation applied (fallback off, cost cap, rollback).
- [ ] Regression test added.
- [ ] HANDOFF/open questions updated.
