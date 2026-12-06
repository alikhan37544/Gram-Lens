import { MMKV } from 'nitro-mmkv'

/**
 * App-private synchronous storage. MMKV is 64-bit only on Android; every
 * current emulator/device ABI used by NitroUI is 64-bit.
 */
const store = new MMKV({ id: 'gramlens' })

const DEFAULT_API_BASE = 'http://10.0.2.2:8000/api'

export function normalizeApiBase(value: string): string {
  const trimmed = value.trim().replace(/\/+$/, '')
  if (!trimmed) return DEFAULT_API_BASE
  if (!/^https?:\/\/[^/\s]+/i.test(trimmed)) return DEFAULT_API_BASE
  return trimmed
}

export function getApiBase(): string {
  return normalizeApiBase(store.getString('api_base') ?? DEFAULT_API_BASE)
}

export function setApiBase(value: string): string {
  const normalized = normalizeApiBase(value)
  store.set('api_base', normalized)
  return normalized
}

export function resetApiBase(): string {
  store.remove('api_base')
  return DEFAULT_API_BASE
}

export { DEFAULT_API_BASE }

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

export function removeKey(key: string): void {
  store.remove(key)
}

export function readNumber(key: string, fallback = 0): number {
  return store.getNumber(key) ?? fallback
}

export function writeNumber(key: string, value: number): void {
  store.set(key, value)
}
