# Hosting without the owner's PC

**Checked:** 2026-12-06. Prices and free-tier terms change; verify before paying.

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
- Keep `SEARCH_PROVIDER=none` unless a capped search provider is added.

## Primary sources

- Fly pricing: <https://fly.io/docs/about/pricing/>; Free plan: <https://fly.io/docs/about/free-plan/>; volumes: <https://fly.io/docs/volumes/overview/>
- Oracle Always Free: <https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm>; FAQ: <https://www.oracle.com/cloud/free/faq/>
- GCP free tier: <https://cloud.google.com/free/docs/free-cloud-features>; IPv4 pricing: <https://cloud.google.com/vpc/network-pricing>
- Vercel limits: <https://vercel.com/docs/functions/limitations>; runtime filesystem: <https://vercel.com/docs/functions/runtimes>
- SQLite WAL: <https://www.sqlite.org/wal.html>; SQLite over network storage: <https://www.sqlite.org/useovernet.html>
- Litestream R2: <https://litestream.io/guides/s3-compatible/>; Caddy HTTPS: <https://caddyserver.com/docs/automatic-https>
