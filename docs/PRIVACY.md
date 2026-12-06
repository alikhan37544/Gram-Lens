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

- Raw photos: 90 days by default; configurable.
- Derived meal JSON, corrections, and eval records: retained for the personal gold set unless you delete them.
- Backups: Litestream/R2 retention; deleted data is purged from backups according to the runbook, not instantly.
- You can export your data and delete a meal or the account.

## Your choices

- Enable/disable fallbacks (`ALLOW_FALLBACKS`, `ALLOW_OPENCODE_GO`).
- Hide calorie numbers in the UI.
- Delete photos after analysis.
- Export JSON/CSV (optionally with photos).
- Delete all data.

## Security

- HTTPS, HTTP-only session cookie, Argon2 password hash, optional TOTP.
- Keys are server-side only; never in client bundles.
- EXIF GPS stripped; uploads validated and re-encoded.
- Prompt-injection defenses for notes/OCR/web text.

## Contact

Add the owner’s grievance/privacy contact before public use. For India DPDP: personal/domestic single-user use may fall outside commercial obligations; re-evaluate before sharing. Verify current Rules dates with counsel.
