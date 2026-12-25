# GramLens Android (NitroUI)

Native Android client for the personal GramLens server, built with **NitroUI 0.4.0** by Margelo
(`nitro-ui-renderer`, `nitro-ui-navigation`, `nitro-ui-cli`). React and TypeScript, real Android
views. No React Native, Expo, Capacitor, or WebView.

The app is a standalone Bun project. It is intentionally **not** part of the root pnpm workspace.

## Download

- Signed APK: <https://github.com/alikhan37544/Gram-Lens/releases/tag/android-v1.1.0>
- The hosted server is prefilled (`https://gramlens.fly.dev/api`).
- Install on Android 8.0+ (API 26); allow install from unknown sources for the
  browser or file manager you use.
- Updates must be signed with the same release key. The key and passwords live
  only in the gitignored `secrets/` folder (`gramlens-release.jks`,
  `android-signing.env`); never commit or upload them.

## What works

- Password login against `POST /api/auth/login` plus device-link Google sign-in
  (`/link?code=…` in the browser), CSRF bootstrap from `GET /api/auth/csrf`, session persisted
  across launches.
- **Today**: calories/range, macro bars, goal remaining, meal cards with category and summary,
  empty state. (The demo action is web-dev only.)
- **Capture**: Android system photo picker for top-down plus 45°/scale/label evidence photos,
  meal category chips (Breakfast/Lunch/Dinner/Snacks), note, oil level, scale mode with manual
  grams, multipart upload to `POST /api/meals/analyze`.
- **Processing**: polls `GET /api/jobs/{id}` every second, stage labels, background-safe exit.
- **Review**: verbal meal summary, editable meal category, per-item helpings (grams/range/oil
  scale together), totals and range, confidence, uncertainty-first item cards, gram slider,
  meal-level oil, note, save via `PATCH /api/meals/{id}`, delete via `DELETE /api/meals/{id}`.
- **Settings**: goals, units, hide calories, API base URL, JSON export to Downloads, account
  deletion, privacy/terms, sign out.
- Medical/allergen disclaimer and eating-disorder guardrails on every relevant screen.

## Requirements

| Tool | Version |
|---|---|
| Bun | 1.4.x |
| JDK | 17 |
| Android SDK | 36 |
| Android NDK | 29.0.14206865 |
| CMake | 3.22.1 |
| Device | API 26+ emulator or phone |

The local build used:

```text
Bun      ~/.bun/bin/bun (1.4.5)
JDK      ~/.local/jdk17 (Temurin 17.0.21.1)
SDK      ~/.local/android-sdk
export JAVA_HOME="$HOME/.local/jdk17"
export ANDROID_HOME="$HOME/.local/android-sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export PATH="$HOME/.bun/bin:$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$PATH"
```

`android/local.properties` (gitignored) can point at the SDK:

```properties
sdk.dir=/home/<you>/.local/android-sdk
```

## Install and run

```bash
cd apps/android
bun install                     # also runs `nitro-ui prepare`
bun run typecheck
bun run start                   # press `a` for Android
# or, with a connected device/emulator:
adb devices
bun run android --device <serial>
```

Build an APK without a device:

```bash
bun run android --build-only
# debug APK: android/app/build/outputs/apk/debug/app-debug.apk
```

Release (requires a real keystore; the release build is unsigned otherwise):

```bash
export GRAMLENS_KEYSTORE=/absolute/path/release.jks
export GRAMLENS_KEYSTORE_PASSWORD=...
export GRAMLENS_KEY_ALIAS=...
export GRAMLENS_KEY_PASSWORD=...
bun run android --build-only --release
```

Never ship a release APK signed with the debug key.

Run `bun run nitro-ui upgrade --json` before changing the SDK. `.nitro/` is generated and ignored;
`ios/` and `android/` are app-owned.

## API base URL

- Default: `https://gramlens.fly.dev/api` (hosted server).
- In-app override: **Settings → Server → API base URL**, or the **Change server** link on the
  login screen.
- Local emulator: `http://10.0.2.2:8000/api`. Physical device on the LAN: enter the
  computer's IP, for example `http://192.168.1.20:8000/api`. The debug build allows cleartext HTTP
  (`android/app/src/debug/AndroidManifest.xml`); a release build should use HTTPS.
- The app holds **no provider keys** and calls only the GramLens API.

The base URL is stored in MMKV. Changing servers signs the app out; cookies are kept per base URL.

## Auth design and limitations

The API is unchanged. The client does:

1. `GET /api/auth/csrf` → token + `Set-Cookie: gramlens_csrf=…`
2. `POST /api/auth/login` with `X-CSRF-Token` and the CSRF cookie → session cookie
3. `GET /api/auth/me` → canonical user + CSRF token

**No native cookie jar.** NitroUI's global `fetch` is Cronet-backed, and the engine is built without
a cookie store:

- `nitro-networking/android/src/main/java/com/margelo/nitro/networking/CronetTransport.kt:18-35`
  (`CronetEngine.Builder` with storage/cache only; no `CookieStore`).
- `nitro-networking/android/src/main/java/com/margelo/nitro/networking/FetchRequest.kt:100-114`
  sends only caller-supplied headers.

So `src/api/client.ts` implements a small explicit cookie jar: it reads `Set-Cookie` lines via
`Headers.getSetCookie()`, stores `name=value` pairs in app-private MMKV, and sends a `Cookie`
header. CSRF is mirrored as both the cookie and `X-CSRF-Token` (double submit). This is a
client-side implementation of the existing contract, not an auth bypass and not an API change.

**Storage is not encrypted.** MMKV is app-private but unencrypted. Use a device lock; avoid shared
or rooted devices until a Keystore-backed store or short-lived bearer token exists.

**Secure password entry.** NitroUI 0.4.0 `TextInput` exposes no `secureTextEntry` (or keyboard type)
prop: `nitro-ui-renderer/src/components/TextInput/TextInputProps.ts:8-25`. The password and
account-deletion flow therefore use a native masked `AlertDialog` in `Modules/GramLensNative`.
Grams and base URL use the normal `TextInput` for now.

## Camera / photos

There is no camera or image-picker package in NitroUI 0.4.0, and the runtime manifest only requests
`INTERNET`. The app-local Nitro module `Modules/GramLensNative` registers
`ActivityResultContracts.PickVisualMedia` on the host `NitroActivity`, so no storage/camera
permission is needed.

- The chosen image is decoded, oriented, downscaled to a 1600 px long edge, re-encoded as JPEG
  quality 88, and written to the app cache. GPS/EXIF is dropped by the re-encode.
- The capture screen previews that file through `ImageFactory.loadFromFileAsync`; a replaced photo
  and the photos of a successful upload are deleted from the cache (`deletePhoto`).
- Upload uses Nitro networking multipart with a `fileUri`; the content resolver reads the cache file.
- **Limitation:** this is the system photo picker, not a live in-app camera with a plate outline or
  auto-capture. CameraX and the guide overlay are follow-up work. Nothing fakes a camera preview.

## Other NitroUI 0.4.0 limitations found

| Gap | Evidence | Handling |
|---|---|---|
| No URL image source and no shared/disk cache | `nitro-ui-renderer/src/components/Image/Image.tsx` accepts bundled assets, an `ImageLoader`, or a loaded `Image`; file paths load through `ImageFactory.loadFromFileAsync`, exported from `nitro-ui-renderer/hybrids` (`hybrids.ts:15`) and implemented on Android (`HybridImageFactory.kt`) | Picked-photo preview works from the cache path; meal-history thumbnails still need a fetch → `ImageLoader` path because there is no shared image cache |
| No accessibility props (`accessibilityLabel`, roles) | Not present in `SharedViewProps` / `Text` / `Pressable` equivalents | All interactive rows are ≥44 dp and use plain-language labels; TalkBack completeness is not claimed |
| No slider component | No slider in the component list | `ReviewScreen` uses a `PanGestureRecognizer` gram slider plus ±10 g buttons |
| No clipboard/filesystem module | No public FS API; `nitro-mmkv` is key-value only | Export is written to `Downloads/GramLens/*.json` by the native module |
| No JS `Intl` guarantee | Nitro runtime docs list `URL`, timers, etc. — not `Intl` | Dates/times are formatted manually from the API ISO string |

Meal history rows are text-first and image-light for the MVP. The API remains the source of truth.

## Project layout

```text
apps/android/
  src/
    App.tsx                  auth gate + native stack
    api/client.ts            fetch, cookie jar, CSRF, endpoints
    api/types.ts             API shapes mirrored from apps/web/lib/types.ts
    components/              ui, bottom nav, meal card
    lib/storage.ts           MMKV keys, API base URL
    screens/                 Login, Main (Today/Capture/Settings), Processing, Review, Legal
    state/AppContext.tsx     session, profile, tab, data refresh
  Modules/GramLensNative/    photo picker, masked password dialog, confirm, Downloads export
  android/                   app-owned Gradle project
  ios/                       starter project (Android is the target here)
```

## Verification

```text
$ bun run typecheck
$ tsc --noEmit
(clean)

$ bun run nitro-ui upgrade --json
status: current, sdkVersion 0.4.0, Android revision 2

$ bun run android --build-only
BUILD SUCCESSFUL
Built app.gramlens:
  android/app/build/outputs/apk/debug/app-debug.apk   (93 MB, two ABIs)

$ bun run android --build-only --release
BUILD SUCCESSFUL
  android/app/build/outputs/apk/release/app-release-unsigned.apk (~31 MB per ABI)

$ curl ... /api/auth/csrf → /api/auth/login → /api/auth/me → /api/meals/today
200/200/200, session + CSRF cookies accepted by the same header set the app sends
```

Runtime smoke test on an Android 36 x86_64 emulator (KVM, headless):

- session persisted across a cold restart (cookie jar in MMKV);
- demo meal loaded Today → Review;
- system photo picker returned a 1600 px JPEG; Analyze reached
  `POST /api/meals/analyze → 202`, the job polled, and Review opened;
- gram slider + per-item oil + Save issued `PATCH /api/meals/{id} → 200` and Today recalculated;
- hide-calories issued `PATCH /api/profile → 200` and changed Today/meal cards;
- goals saved via `PATCH /api/profile → 200`;
- JSON export wrote `Downloads/GramLens/gramlens-export-2026-12-06.json`;
- privacy/terms, the masked password dialog, and the release build's login were exercised.

Device bugs found and fixed during that pass:

- **Password masking:** NitroUI `TextInput` has no secure-entry prop. The native `EditText` needed
  `PasswordTransformationMethod`; setting `setSingleLine()` after `inputType` had silently reset it
  and showed plaintext.
- **Multipart:** `nitro-networking`'s native `FormData` path reads `fieldName` while the public type
  writes `name` (`RequestBody.ts` / `auth` path), so a `{ getParts() }` object threw "Missing
  multipart field name." The client now passes a standard `append`/`forEach` form object.
- **Photo bytes:** `Bitmap.compress` on an OEM-decoded JPEG retained an Exif/MPF segment; the API
  rejected it as MPO ("Unsupported photo format"). The module redraws into a fresh ARGB bitmap before
  JPEG encoding, which drops Exif/MPF.

Release uses a network-security config that permits cleartext only for `10.0.2.2` and `localhost`;
production URLs must be HTTPS. Debug permits cleartext for LAN testing.

## Constraints

- No secrets, no provider calls, no analytics SDK.
- No offline queue, barcode, health sync, restaurant DB, payments, multi-user, or geometry volume.
- API changes are not required for the current client. If a future cookie/Keystore design needs a
  bearer token, that is a separate API decision.
