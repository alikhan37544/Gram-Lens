# Privacy Notice (Draft)

**Status:** draft for the single-user MVP. Legal review required before sharing/public launch.

## What we collect

- Meal photos, optional note, capture time, and photo role.
- Draft and saved meal items, grams, oil level, corrections, and totals.
- Kitchenware profile (dimensions, volume, tare weight).
- Account/session data and operational logs (request ID, latency, token/cost, provider).
- We do **not** intentionally collect GPS; EXIF GPS is stripped.

## Why we use it

- Analyze the meal and return a draft.
- Save/edit meals and improve your personal cache.
- Build the private eval/gold set for accuracy and regression testing.
- Operate, secure, and debug the service.

## Providers

- **Primary:** DeepInfra (US-based data centers; states zero retention by default for ordinary directly hosted inference and no training on API data, subject to its terms/exceptions).
- **Optional fallback:** MiMo Token Plan (Singapore endpoint; credit-based; verify terms/region) and OpenCode Go (DeepSeek model only; Go workspace privacy settings; ZDR agreement renewed monthly—verify current terms).
- If fallbacks are enabled, a failed request may be sent to the next provider. The meal record shows the provider used.
- We do not send photos to a search provider in the MVP (`SEARCH_PROVIDER=none`).

## Retention

- Raw photos and derived meal data: retained until you delete the meal or the account. There is no automated retention purge in Phase 1.
- Backups: no automated backup is configured yet. Export before destructive maintenance; if backups are added later, this notice and the runbook must state their expiry.
- Deleting a meal removes its photos, items, traces, corrections, jobs, and raw eval response immediately. No copy is kept by the app.

## Your choices

- Enable/disable fallbacks (`ALLOW_FALLBACKS`, `ALLOW_OPENCODE_GO`).
- Hide calorie numbers in the UI.
- Export JSON/CSV (optionally with photos).
- Delete a meal or all data.

## Security

- HTTPS in production, HTTP-only session cookie, Argon2 password hash.
- Keys are server-side only; never in client bundles.
- EXIF GPS stripped; uploads validated and re-encoded.
- Notes and OCR are treated as untrusted data in prompts; no web grounding is enabled.

## Contact

Add the owner’s grievance/privacy contact before public use. For India DPDP: personal/domestic single-user use may fall outside commercial obligations; re-evaluate before sharing. Verify current Rules dates with counsel.
