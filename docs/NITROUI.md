# NitroUI notes (Android client)

**Dependency:** `nitro-ui` 0.4.0 (Margelo), commit `2d2f0b0`, MIT.  
**Reviewed:** 2026-12-06. This is a six-day-old 0.x line; native project migrations are expected between releases.

## What works

- Native stack + bottom tabs (`nitro-ui-navigation`).
- Native lists (`RecyclerView`), synchronous rendering on the UI thread.
- Images, global `fetch`/`AbortController`, WebSocket, multipart with `fileUri`.
- MMKV storage; no SQLite package (the API remains the source of truth).

## Build evidence

- Upstream `apps/example` Release APK built successfully on x86-64 Linux: arm64, 28,464 KB, ~14 MB stripped `libNitroUIRuntime.so`, 3m41s with cached dependencies.
- GramLens debug APK: 93 MB (arm64 + x86_64); unsigned release APK: ~55 MB both ABIs / ~31 MB per ABI. Runtime smoke passed on an Android 36 x86_64 emulator against the local mock API: session persistence, demo meal, photo picker → analyze → job → review, save, hide-calories, goals, export, and release login. The hardened build was re-run on the same emulator: login, Today, saved-meal review, repeat, photo preview, and server-url probing.
- Device install on the physical Pixel was blocked because it went offline.

### Device findings beyond the table

- `nitro-networking`’s native multipart path reads `fieldName` while the public `FormDataPart` type uses `name`; a `{ getParts() }` object fails. Use the standard `append`/`forEach` form object.
- OEM JPEGs can retain an Exif/MPF segment and get rejected as MPO; redraw into a fresh ARGB bitmap before JPEG encoding.
- Release uses a network-security config that permits cleartext only for `10.0.2.2`/`localhost`; everything else must be HTTPS.

## Blockers we had to work around

| Gap | Evidence | App-local mitigation |
|---|---|---|
| **Android has no cookie jar** | `nitro-networking` builds Cronet without a cookie store (`CronetTransport.kt:27-33`); global fetch has no `credentials`; issue #1232 | Explicit cookie jar in app-private MMKV, manual `Cookie` header, CSRF cookie mirrored. API unchanged. **Not encrypted at rest.** |
| **No camera/photo picker** | No package or permission helper; runtime manifest only has `INTERNET` | `Modules/GramLensNative`: Android Photo Picker (`PickVisualMedia`) returning a bounded 1600 px JPEG, previewed through `ImageFactory.loadFromFileAsync`. CameraX/guide overlay is follow-up work. |
| **TextInput lacks secure entry / keyboard type / autoFocus** | `TextInputProps.ts:8-25`; issues #905, #953, #1028 | Native masked password dialog via the same module; numeric grams use plain text for now. |
| **No shared/disk image cache** | Per-view `ImageLoader`; PRs #831/#833/#834 open | Keep meal-history rows image-light for MVP; one photo preview is fine. |
| **No accessibility props** | Issues #838/#861/#862/#874 | Native labels are limited; do not claim TalkBack completeness. |
| **No deep links / AppState / background upload** | Issues #1188, #902 | Not needed for the personal MVP. |
| **Google sign-in is not implemented on Android** (ADR-021/023) | The web flow depends on a browser redirect and an `HttpOnly` state cookie; NitroUI has no cookie jar and no deep-link handling (row above) | **Resolved without deep links:** the app uses a device code (`POST /api/auth/device/start`), opens `/link?code=…` with `Linking.openURL`, and polls for the session. No manifest intent filter, no NitroUI fork. Verified by typecheck + debug APK build; the browser hand-off still needs one real-device run. Owner password remains as fallback. |

## Security note

MMKV is unencrypted. A session cookie in app-private storage is sandboxed on a non-rooted device but is not Keystore-grade. Do not use the Android client on a shared/rooted device until a Keystore-backed secure store or a short-lived bearer token exists. This is documented, not hidden.

## Upstream contribution candidate (later)

`perf(renderer/label): cache Android text measurements across recycled rows`  
Evidence: issue #1205; `TextMeasurement.kt:6-26` measures on every request; `HybridLabel.kt:168-174` dirties layout on text change; recycled rows re-measure repeated short labels. Do not duplicate PR #1209 (layout scoping). Proposed first commit: two-entry per-label cache + system `Typeface` cache; second commit: bounded short-label cache only if the Release Harness shows a win. Required: correctness matrix (text/style/constraints/font-scale), Release Harness scenario, exact frame equality, ≥5% UI-thread CPU win; otherwise close it.

## Rules

- NitroUI is a hard dependency; no React Native/Expo/Capacitor/WebView substitution.
- Pin the SDK version; run `bun run nitro-ui upgrade --json` before upgrading.
- `ios/` and `android/` are app-owned; `.nitro/` is generated and ignored.
- No provider keys in the app; API base is configurable.
