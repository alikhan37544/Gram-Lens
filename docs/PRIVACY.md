# Privacy Notice

**Status:** in force for the owner-operated, invite-only tester deployment (ADR-021). Legal review is still required before any public launch.

## What we collect

- Account identity: Google subject id, email, display name, sign-in provider, role, last login.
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

## Accounts and isolation

- Sign-in is Google OAuth, limited to emails the owner allows. The owner can disable an account or change its role (owner/member/viewer) without deleting data.
- Every meal, photo, preset, trace, and correction is scoped to one `user_id`. Other testers cannot read or edit your meals; only the owner has an admin view of account metadata (email, role, status, last login), not your meal contents.
- You can export or delete your own account and data at any time.
- **Android device linking:** the phone shows a short code; approving it in the browser binds that phone to your account. The server stores only a hash of the secret code, and the code is single-use and expires in 10 minutes.

## Providers

- **Primary:** DeepInfra (US-based data centers; states zero retention by default for ordinary directly hosted inference and no training on API data, subject to its terms/exceptions).
- **Optional fallback:** MiMo Token Plan (Singapore endpoint; credit-based; verify terms/region) and OpenCode Go (DeepSeek model only; Go workspace privacy settings; ZDR agreement renewed monthly—verify current terms).
- If fallbacks are enabled, a failed request may be sent to the next provider. The meal record shows the provider used.
- **Sign-in:** Google receives your OAuth request and returns your email/subject. No meal data is sent to Google.
- **Web lookup (off by default):** if the owner enables it, an unresolved food name is sent as a text query to a search provider (Brave). Meal photos are never sent, and results appear only as review candidates with their source URL.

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

Add the owner’s grievance/privacy contact before public launch. For India DPDP: an invite-only personal deployment is not the same as open public use; re-evaluate per-user consent, notice, and erasure obligations before widening access. Verify current Rules dates with counsel.
