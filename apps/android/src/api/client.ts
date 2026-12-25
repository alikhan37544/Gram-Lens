import { getApiBase, readString, writeString } from '../lib/storage'
import type {
  AnalyzeResponse,
  ApiErrorBody,
  AuthConfig,
  AuthMeResponse,
  DevicePoll,
  DeviceStart,
  Job,
  Meal,
  MealCategory,
  MealPatch,
  OilLevel,
  Profile,
  ProfilePatch,
  TodayResponse,
  User,
} from '../api/types'

/**
 * NitroUI installs a native fetch backed by Cronet. It returns response
 * headers (including Get-Cookie) but there is no persistent cookie jar:
 * see nitro-networking/android/src/main/java/com/margelo/nitro/networking/
 * CronetTransport.kt (engine built without a cookie store) and
 * CronetTransport.kt's request builder. We therefore keep a tiny explicit
 * cookie jar in app-private MMKV. The API is unchanged.
 */

type NativeFetchResponse = {
  ok: boolean
  status: number
  headers: { get(name: string): string | null; getSetCookie?: () => string[] }
  text(): Promise<string>
}

type NativeFetchInit = {
  method?: string
  headers?: Record<string, string>
  body?: unknown
}

const nativeFetch = (globalThis as unknown as {
  fetch: (url: string, init?: NativeFetchInit) => Promise<NativeFetchResponse>
}).fetch

export class ApiError extends Error {
  status: number
  code: string
  retryable: boolean
  requestId?: string

  constructor(status: number, code: string, message: string, retryable = false, requestId?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.retryable = retryable
    this.requestId = requestId
  }
}

function jarKey(base: string): string {
  return `cookies:${base}`
}

function readJar(base: string): Record<string, string> {
  const raw = readString(jarKey(base), '')
  if (!raw) return {}
  try {
    const parsed: unknown = JSON.parse(raw)
    if (parsed && typeof parsed === 'object' && !Array.isArray(parsed)) {
      const jar: Record<string, string> = {}
      for (const [name, value] of Object.entries(parsed as Record<string, unknown>)) {
        if (typeof value === 'string') jar[name] = value
      }
      return jar
    }
  } catch {
    // Corrupt jar: start clean rather than send garbage.
  }
  return {}
}

function writeJar(base: string, jar: Record<string, string>): void {
  writeString(jarKey(base), JSON.stringify(jar))
}

function rememberCookie(base: string, line: string): void {
  const first = line.split(';')[0]
  const separator = first.indexOf('=')
  if (separator <= 0) return
  const name = first.slice(0, separator).trim()
  const value = first.slice(separator + 1).trim()
  if (!name) return
  const jar = readJar(base)
  const lower = line.toLowerCase()
  const clears = value === '' || /max-age\s*=\s*0\b/.test(lower)
  if (clears) {
    delete jar[name]
  } else {
    jar[name] = value
  }
  writeJar(base, jar)
}

export function cookieHeader(base: string): string {
  return Object.entries(readJar(base))
    .map(([name, value]) => `${name}=${value}`)
    .join('; ')
}

export function clearSessionCookies(base = getApiBase()): void {
  const jar = readJar(base)
  for (const name of Object.keys(jar)) {
    if (name === 'gramlens_session' || name === 'gramlens_csrf') delete jar[name]
  }
  writeJar(base, jar)
  writeString(`csrf:${base}`, '')
}

export function getCsrf(base = getApiBase()): string {
  return readString(`csrf:${base}`, '')
}

export function setCsrf(token: string, base = getApiBase()): void {
  writeString(`csrf:${base}`, token)
  const jar = readJar(base)
  jar.gramlens_csrf = token
  writeJar(base, jar)
}

function isUnsafe(method: string): boolean {
  return !['GET', 'HEAD', 'OPTIONS'].includes(method.toUpperCase())
}

/**
 * The app registers this once in AppContext. A 401 (expired session) clears
 * the cookie jar and returns to the login screen instead of dead-ending every
 * screen with "Authentication required."
 */
let unauthorizedHandler: (() => void) | null = null

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

export type RequestOptions = {
  method?: string
  body?: unknown
  headers?: Record<string, string>
}

export async function apiRequest<T>(
  path: string,
  options: RequestOptions = {},
  retryOnCsrf = true,
): Promise<T> {
  const base = getApiBase()
  const method = (options.method ?? 'GET').toUpperCase()
  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...(options.headers ?? {}),
  }
  const cookies = cookieHeader(base)
  if (cookies) headers.Cookie = cookies
  if (isUnsafe(method)) {
    const csrf = getCsrf(base)
    if (csrf) headers['X-CSRF-Token'] = csrf
  }
  if (typeof options.body === 'string' && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }

  let response: NativeFetchResponse
  try {
    response = await nativeFetch(`${base}${path}`, {
      method,
      headers,
      body: options.body,
    })
  } catch (error) {
    console.error('[GramLens] request failed', error)
    throw new ApiError(
      0,
      'network_error',
      `Could not reach the GramLens server at ${base}. Check the API base URL and that the API is running.`,
      true,
    )
  }

  const setCookies =
    typeof response.headers.getSetCookie === 'function' ? response.headers.getSetCookie() : []
  for (const line of setCookies) rememberCookie(base, line)

  const text = await response.text()
  let payload: unknown = undefined
  if (text) {
    try {
      payload = JSON.parse(text)
    } catch {
      payload = undefined
    }
  }

  if (!response.ok) {
    const body = payload as ApiErrorBody | undefined
    const code = body?.error?.code ?? `http_${response.status}`

    if (response.status === 401) {
      unauthorizedHandler?.()
    }

    // A stale CSRF token (server restart or rotated secret) fails once; refresh
    // and replay the write exactly once. Never loop.
    if (response.status === 403 && retryOnCsrf && isUnsafe(method)) {
      let refreshed = false
      try {
        await refreshCsrf()
        refreshed = true
      } catch {
        // Surface the original 403; the refresh failure adds no useful detail.
      }
      if (refreshed) return apiRequest<T>(path, options, false)
    }

    throw new ApiError(
      response.status,
      code,
      body?.error?.message ?? `Request failed (HTTP ${response.status}).`,
      body?.error?.retryable ?? (response.status >= 500 || response.status === 429),
      body?.error?.request_id,
    )
  }
  return payload as T
}

/** Reachability probe for a not-yet-saved base URL. Never writes the setting. */
export async function probeServer(base: string): Promise<void> {
  let response: NativeFetchResponse
  try {
    response = await nativeFetch(`${base}/health`, {
      method: 'GET',
      headers: { Accept: 'application/json' },
    })
  } catch {
    throw new ApiError(
      0,
      'network_error',
      `Could not reach ${base}. Check the address and that the API is running.`,
      true,
    )
  }
  await response.text()
  if (!response.ok) {
    throw new ApiError(
      response.status,
      'health_failed',
      `${base} answered HTTP ${response.status}. Check that this is the GramLens API.`,
    )
  }
}

/* ------------------------------------------------------------------ */
/* Auth                                                               */
/* ------------------------------------------------------------------ */

export async function refreshCsrf(): Promise<string> {
  const base = getApiBase()
  const result = await apiRequest<{ csrf_token: string }>('/auth/csrf')
  setCsrf(result.csrf_token, base)
  return result.csrf_token
}

export async function signIn(password: string): Promise<User> {
  await refreshCsrf()
  await apiRequest<{ user: User }>('/auth/login', {
    method: 'POST',
    body: JSON.stringify({ password }),
  })
  const me = await apiRequest<AuthMeResponse>('/auth/me')
  if (me.csrf_token) setCsrf(me.csrf_token)
  return me.user
}

export async function fetchMe(): Promise<AuthMeResponse> {
  const me = await apiRequest<AuthMeResponse>('/auth/me')
  if (me.csrf_token) setCsrf(me.csrf_token)
  return me
}

/**
 * Device-link sign-in (ADR-023). NitroUI has no cookie jar and no deep links, so
 * the app opens the browser, the user approves a short code there, and this app
 * polls for a session. The token is written into the same explicit jar the rest
 * of the client already uses.
 */
export function adoptSession(sessionToken: string, csrfToken: string): void {
  const base = getApiBase()
  const jar = readJar(base)
  jar.gramlens_session = sessionToken
  jar.gramlens_csrf = csrfToken
  writeJar(base, jar)
  writeString(`csrf:${base}`, csrfToken)
}

export function getAuthConfig(): Promise<AuthConfig> {
  return apiRequest<AuthConfig>('/auth/config')
}

export function startDeviceLink(): Promise<DeviceStart> {
  return apiRequest<DeviceStart>('/auth/device/start', { method: 'POST' })
}

export function pollDeviceLink(deviceCode: string): Promise<DevicePoll> {
  return apiRequest<DevicePoll>('/auth/device/poll', {
    method: 'POST',
    body: JSON.stringify({ device_code: deviceCode }),
  })
}

export async function signOut(): Promise<void> {
  try {
    await apiRequest('/auth/logout', { method: 'POST' })
  } catch {
    // Clearing the local session is the important part; the server cookie
    // expires on its own if logout cannot be reached.
  }
  clearSessionCookies()
}

/* ------------------------------------------------------------------ */
/* Meals, jobs, profile                                               */
/* ------------------------------------------------------------------ */

export function getToday(tz = 'Asia/Kolkata'): Promise<TodayResponse> {
  return apiRequest<TodayResponse>(`/meals/today?tz=${encodeURIComponent(tz)}`)
}

export function getMeal(mealId: string): Promise<Meal> {
  return apiRequest<Meal>(`/meals/${encodeURIComponent(mealId)}`)
}

export function patchMeal(mealId: string, patch: MealPatch): Promise<Meal> {
  return apiRequest<Meal>(`/meals/${encodeURIComponent(mealId)}`, {
    method: 'PATCH',
    body: JSON.stringify(patch),
  })
}

export function deleteMeal(mealId: string): Promise<unknown> {
  return apiRequest(`/meals/${encodeURIComponent(mealId)}`, { method: 'DELETE' })
}

/** Copies a reviewed meal to now as a fresh draft; no provider call is made. */
export function repeatMeal(mealId: string): Promise<Meal> {
  return apiRequest<Meal>(`/meals/${encodeURIComponent(mealId)}/repeat`, {
    method: 'POST',
    body: JSON.stringify({}),
  })
}

export function getJob(jobId: string): Promise<Job> {
  return apiRequest<Job>(`/jobs/${encodeURIComponent(jobId)}`)
}

export function demoMeal(): Promise<unknown> {
  return apiRequest('/meals/demo', { method: 'POST' })
}

export function getProfile(): Promise<Profile> {
  return apiRequest<Profile>('/profile')
}

export function patchProfile(patch: ProfilePatch): Promise<Profile> {
  return apiRequest<Profile>('/profile', { method: 'PATCH', body: JSON.stringify(patch) })
}

export function deleteAccount(password: string): Promise<unknown> {
  return apiRequest('/me', {
    method: 'DELETE',
    body: JSON.stringify({ password, confirm: 'DELETE' }),
  })
}

export function exportData(): Promise<unknown> {
  return apiRequest('/export?photos=0')
}

/* ------------------------------------------------------------------ */
/* Multipart analyze                                                  */
/* ------------------------------------------------------------------ */

export type FormPart = {
  name: string
  value?: string
  fileUri?: string
  fileName?: string
  mimeType?: string
}

/**
 * NitroUI 0.4.0's native FormData path expects `fieldName`, while the public
 * FormDataPart type uses `name` (nitro-networking/src/RequestBody.ts). A plain
 * `{ getParts() }` object therefore throws "Missing multipart field name."
 * Use the standard append/forEach shape, which normalizeFormData handles.
 */
type FormValue = string | { uri: string; fileName: string; type: string }

function createForm(entries: Array<{ name: string; value: FormValue }>) {
  return {
    append(name: string, value: FormValue) {
      entries.push({ name, value })
    },
    forEach(callback: (value: FormValue, name: string) => void) {
      for (const entry of entries) callback(entry.value, entry.name)
    },
  }
}

export type AnalyzePhoto = {
  path: string
  /** top_down | angle_45 | scale | label — the evidence role, not a caption. */
  role: string
}

export type AnalyzeInput = {
  photos: AnalyzePhoto[]
  note: string
  oilLevel: OilLevel
  scaleMode: string
  manualGrams?: number | null
  idempotencyKey: string
  eatenAt: string
  mealCategory?: MealCategory
}

export async function analyzeMeal(input: AnalyzeInput): Promise<AnalyzeResponse> {
  const metadata = {
    note: input.note.trim() || undefined,
    ...(input.mealCategory ? { meal_category: input.mealCategory } : {}),
    // Pinned with the idempotency key: recomputing it on retry changes the
    // payload hash and turns a lost response into a permanent 409.
    eaten_at: input.eatenAt,
    oil_level: input.oilLevel,
    photos: input.photos.map((photo, index) => ({
      photo_id: `p${index + 1}`,
      role: photo.role,
    })),
    scale_mode: input.scaleMode,
    manual_weights:
      input.manualGrams && input.manualGrams > 0
        ? [{ temp_id_or_hint: 'total', grams: input.manualGrams }]
        : [],
    kitchenware_ids: [],
    idempotency_key: input.idempotencyKey,
  }
  const entries: Array<{ name: string; value: FormValue }> = input.photos.map((photo, index) => ({
    name: 'photos',
    value: {
      uri: photo.path,
      fileName: `gramlens-${photo.role}-${index + 1}-${Date.now()}.jpg`,
      type: 'image/jpeg',
    },
  }))
  entries.push({ name: 'metadata', value: JSON.stringify(metadata) })
  const form = createForm(entries)
  return apiRequest<AnalyzeResponse>('/meals/analyze', {
    method: 'POST',
    body: form,
  })
}
