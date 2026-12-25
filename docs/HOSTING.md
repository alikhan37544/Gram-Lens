# Hosting without the owner's PC

**Checked:** 2026-12-06. Prices and free-tier terms change; verify before paying.

## Implemented deployment (2026-12-06)

The app is live at **https://gramlens.fly.dev** in the personal org
("Ali Khan (Akz)", canonical Fly CLI slug `personal`), region `sin`.

| Item | Value |
|---|---|
| App | `gramlens` |
| Machine | one `shared-cpu-1x`, 512 MB, always available, **suspends on idle** |
| Disk | `gramlens_data`, 1 GB, encrypted, mounted at `/data` |
| Image | one container: Next.js 16 standalone on `:3000`, Uvicorn on `127.0.0.1:8000` |
| TLS | Fly-managed `gramlens.fly.dev` certificate, force HTTPS |
| Secrets | `APP_PASSWORD_HASH`, `SESSION_SECRET`, `DEEPINFRA_API_KEY` |
| Backups | Fly daily volume snapshots, 5-day retention (no off-box copy yet) |

Why one app instead of the Vercel split below: one origin means the session
cookie and `/api/*` proxy cannot drift, there is only one machine to pay for,
and the PWA and API deploy together. Next rewrites `/api/*` to loopback; Fly only
exposes port 3000. `GET /api/health` is the external check.

### Cost guardrails

- `auto_stop_machines = "suspend"`, `auto_start_machines = true`,
  `min_machines_running = 0`: an idle machine is billed only for rootfs.
- One machine, one 1 GB volume, no Managed Postgres, no dedicated IPv4, no
  static egress IP, no extra certificates.
- Worst case if suspend never triggers: 512 MB in `sin` ≈ $4.68/mo + $0.15
  volume ≈ **$4.83/mo**, under the $5 monthly Free allowance before egress.
  With suspend working, usage is typically well under $1/mo.
- Set a billing alert at <https://fly.io/dashboard/personal/billing> and check
  the Upcoming Invoice after the first week. Fly has no hard spend cap.
- The account is on the Free plan; `fly orgs list` shows the only org as
  `PERSONAL`. Do not create a second org or a second machine.

### Limits and monitoring

| Resource | Current cap | How to stay inside it |
|---|---|---|
| Fly compute/storage | Free plan: $5/mo allowance, one 512 MB machine, 1 GB volume | One machine, suspend on idle, no Postgres/dedicated IP/second volume. Check `fly billing show -o ali-khan-akz`; a $4 spend alert is set. |
| DeepInfra | App-enforced $0.10/day, $1.00/month, $0.01/meal | No fallbacks, no search, one provider. At ~$0.0007/meal the monthly cap is thousands of meals; the daily cap stops a runaway loop. |
| Photos | 1 GB volume, ~900 MB free | Photos are compressed to ~150–300 KB. That is roughly 3,000+ photos; export/delete old meals or grow the volume to 2 GB (+$0.15/mo) if needed. |
| GitHub | Release asset limit 2 GB | APK is 58 MB; APKs and keystores are never committed. |
| Android signing | One release key | Back up `secrets/gramlens-release.jks` and `secrets/android-signing.env`; losing them means future updates cannot install over the current app. |

The Free plan’s $5 is applied as a monthly allowance; the card is charged only
above it. Usage is visible in `fly billing show -o ali-khan-akz` and
`fly billing usage -o ali-khan-akz`. The spend alert reports the invoice after
credits, so use it as an overage warning, not as a precise $5 meter.

### Operating commands

```bash
export FLY_API_TOKEN="$(cat secrets/fly.token)"   # local, gitignored
fly status -a gramlens
fly logs -a gramlens
fly ssh console -a gramlens -C "ls -lh /data"
fly volumes snapshots list vol_4m3qxnzkoqw2jg6v -a gramlens
fly secrets list -a gramlens
fly deploy -a gramlens --ha=false
```

Rotate the exposed DeepInfra key and update the deployed secret:

```bash
fly secrets set DEEPINFRA_API_KEY='<new-key>' -a gramlens
```

That restarts the machine. Do not put the key in `fly.toml` or the repo.

### Backup/restore

Fly keeps five daily volume snapshots. That protects against a bad write, not
against losing the app/volume/account. Before relying on the log, add an
off-box copy (Litestream to R2, or a nightly `sqlite3 .backup` + `restic` for
`/data/photos`). Restore procedure: create a volume from the snapshot or copy
`app.db` and `photos/` into a fresh `/data`, deploy, then verify Today and one
meal before pointing the phone at it.

### What is still not verified

- Provider key rotation: the deployed `DEEPINFRA_API_KEY` is the earlier exposed
  key. Rotate it.
- A restore from snapshot has not been rehearsed.
- The 5-plate Nutrition5k smoke is in `docs/EVAL.md`; it is not an Indian
  accuracy claim.

## The constraint

GramLens is a one-machine workload, not a serverless app:

- one Uvicorn worker (`Dockerfile`, `--workers 1`);
- an in-process asyncio job runner (`apps/api/app/jobs.py`);
- SQLite WAL, which must stay on a local disk with one writer;
- photos on a persistent volume;
- a cookie session and same-origin proxy.

Any host that sleeps, freezes after the response, horizontally scales, or gives only an ephemeral filesystem is wrong for the API. Do **not** put the FastAPI service on Vercel, Cloudflare Workers, Render Free, or Railway Free as-is.

## Recommendation

**Fly.io Free plan, one always-on machine + persistent volume; Next.js on Vercel Hobby proxying `/api/*` to Fly.** This uses the current stack with no code change.

| Item | Choice |
|---|---|
| API | `shared-cpu-1x`, 512 MB, one Machine, region `sin` |
| Disk | 1–5 GB Fly volume mounted at `/data` |
| PWA | Vercel Hobby, `API_PROXY_TARGET=https://<api-host>` |
| Backups | Litestream (SQLite) + restic (photos) to Cloudflare R2 |
| Cost | ~$4.89/mo with 1 GB volume; budget **$6/mo** |

Why: Fly stays up with `auto_stop_machines=false` and `min_machines_running=1`, volumes are local and persistent, TLS is automatic, and the Free plan’s $5 monthly credit covers this size. The ceiling is 512 MB RAM and 5 GB disk. A single Machine/volume is a single point of failure; off-box backups and a rebuild runbook are mandatory.

### Deploy

```bash
fly auth login
fly launch --no-deploy          # existing fly.toml; keep one machine
fly volumes create gramlens_data --size 1 --region sin
fly secrets set APP_ENV=production APP_PASSWORD='...' SESSION_SECRET='...' \
  DEEPINFRA_API_KEY='...' VLM_PROVIDER=deepinfra VLM_FALLBACK_CHAIN=none \
  ALLOW_FALLBACKS=false ALLOW_OPENCODE_GO=false
fly deploy
fly scale count 1
```

Set `API_PROXY_TARGET=https://<api-host>` in Vercel Production, deploy the web app, then verify `https://<web-host>/api/health`, login, one mock analysis, export, and delete. The API’s `APP_BASE_URL` must be the **web** origin (the browser’s origin), not the Fly hostname.

### Backups

```bash
# SQLite to R2, continuous
litestream replicate /data/app.db s3:https://<account>.r2.cloudflarestorage.com/gramlens-backups/app.db

# Photos, nightly
restic -r s3:https://<account>.r2.cloudflarestorage.com/gramlens-backups/restic backup /data/photos
```

Restore into a fresh volume, run `fly deploy`, and check Today before pointing DNS back. Fly’s volume snapshots are not a backup substitute.

## Runner-up: Oracle Cloud Always Free A1

**2 OCPU / 12 GB, 200 GB block storage, 10 TB/month egress, $0.** Best raw capacity, and a Mumbai/Hyderabad home region is possible. Run Docker Compose with Caddy (or Cloudflare Tunnel) for API + PWA.

Caveats: Oracle may reclaim an instance if CPU, network, and memory all stay under 20% over 7 days; accounts idle 30 days may be suspended; A1 capacity errors are common; signup needs a card and phone. Mitigate with off-box backups, a monthly console login, and a rebuild runbook. A1 is arm64; build `linux/arm64`.

## Other options

| Option | Verdict |
|---|---|
| GCP e2-micro | Normal always-free VM, but public IPv4 is ~$3.65/mo; US-only; 1 GB RAM / 30 GB disk. Good if you want a boring VM. |
| Render Free / Railway Free | Sleep + ephemeral disk. Do not use for SQLite, photos, or jobs. |
| Northflank Sandbox | Always-on free resources, persistent volumes, but docs say not for production and a card is required. |
| Cloudflare Tunnel | Excellent way to expose a home/Oracle box without a public IP; not a host. |
| Neon / Turso / Supabase | Managed DB only; migrating off SQLite adds rewrite for no benefit here. |
| Vercel for the API | Read-only FS, ephemeral `/tmp`, 4.5 MB Hobby body cap, no durable jobs. Frontend only. |

## Failure modes to design for

- **Idle reclamation** (Oracle): keep real memory use above 20% or accept rebuilds.
- **Sleep/spin-down** (Render/Railway): breaks the in-process job runner.
- **Ephemeral disk**: loses SQLite and photos on every deploy.
- **512 MB OOM**: decompression-bomb pixel cap is now enforced; watch photo concurrency.
- **Single volume**: host loss is downtime; restore from Litestream/restic.
- **Billing cliff**: Fly moves the org to Pay As You Go if the month exceeds $5; set a billing alert.

## Security checklist

- HTTPS only; HSTS is set by the web app in production.
- Firewall: expose 80/443 only; SSH restricted to the owner’s IP.
- Provider keys live in Fly secrets / Vercel env, never in the repo.
- Rotate DeepInfra/MiMo/OpenCode keys before live use.
- Backups encrypted at rest; test a restore.
- Keep `SEARCH_PROVIDER=none` / `SEARCH_ENABLED=false` unless a capped search provider and its key are configured (ADR-022).

## Primary sources

- Fly pricing: <https://fly.io/docs/about/pricing/>; Free plan: <https://fly.io/docs/about/free-plan/>; volumes: <https://fly.io/docs/volumes/overview/>
- Oracle Always Free: <https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm>; FAQ: <https://www.oracle.com/cloud/free/faq/>
- GCP free tier: <https://cloud.google.com/free/docs/free-cloud-features>; IPv4 pricing: <https://cloud.google.com/vpc/network-pricing>
- Vercel limits: <https://vercel.com/docs/functions/limitations>; runtime filesystem: <https://vercel.com/docs/functions/runtimes>
- SQLite WAL: <https://www.sqlite.org/wal.html>; SQLite over network storage: <https://www.sqlite.org/useovernet.html>
- Litestream R2: <https://litestream.io/guides/s3-compatible/>; Caddy HTTPS: <https://caddyserver.com/docs/automatic-https>
