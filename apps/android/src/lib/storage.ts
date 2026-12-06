import { MMKV } from 'nitro-mmkv'

/**
 * App-private synchronous storage. MMKV is 64-bit only on Android; every
 * current emulator/device ABI used by NitroUI is 64-bit.
 */
const store = new MMKV({ id: 'gramlens' })

export const DEFAULT_API_BASE = 'https://gramlens.fly.dev/api'

export type ApiBaseResult = { ok: true; value: string } | { ok: false; error: string }

/**
 * Validates a user-entered API base. A bare host gets `/api` appended; any
 * other path is rejected instead of being replaced by the emulator default.
 */
export function normalizeApiBase(value: string): ApiBaseResult {
  const trimmed = value.trim()
  if (!trimmed) {
    return { ok: false, error: 'Enter the server address, for example https://gramlens.fly.dev/api.' }
  }
  const withoutSlash = trimmed.replace(/\/+$/, '')
  const match = /^(https?):\/\/([^/?#\s]+)(\/[^?#\s]*)?$/i.exec(withoutSlash)
  if (!match) {
    return { ok: false, error: 'Use a full http:// or https:// address without spaces.' }
  }
  const path = match[3] ?? ''
  if (!path || path === '/') return { ok: true, value: `${withoutSlash}/api` }
  if (path.toLowerCase() === '/api') return { ok: true, value: `${match[1].toLowerCase()}://${match[2]}/api` }
  return {
    ok: false,
    error: 'The address must end in /api (for example https://gramlens.fly.dev/api).',
  }
}

export function getApiBase(): string {
  const stored = store.getString('api_base')
  if (!stored) return DEFAULT_API_BASE
  const normalized = normalizeApiBase(stored)
  // Stored values are validated before saving; legacy bare hosts get /api.
  return normalized.ok ? normalized.value : DEFAULT_API_BASE
}

/** Saves an already validated base. Throws rather than silently falling back. */
export function setApiBase(value: string): string {
  const normalized = normalizeApiBase(value)
  if (!normalized.ok) throw new Error(normalized.error)
  store.set('api_base', normalized.value)
  return normalized.value
}

export function readString(key: string, fallback = ''): string {
  return store.getString(key) ?? fallback
}

export function writeString(key: string, value: string): void {
  store.set(key, value)
}

export function readBool(key: string, fallback = false): boolean {
  return store.getBoolean(key) ?? fallback
}

export function writeBool(key: string, value: boolean): void {
  store.set(key, value)
}
