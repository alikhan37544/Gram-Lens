import { useSyncExternalStore } from 'react'
import type { OilLevel, ScaleMode } from '../api/types'

/**
 * The capture draft lives outside the screen component so a tab switch does
 * not throw away a picked photo, the note, oil, scale, or the idempotency
 * identity of the upload. NitroUI has no `display: none`, so the tab panes
 * unmount; this store is the smallest way to keep intent.
 */
export type CaptureDraft = {
  topPhoto: string
  anglePhoto: string
  note: string
  /** null means "follow the profile oil default". */
  oil: OilLevel | null
  scale: ScaleMode
  manualGrams: string
  idempotencyKey: string
  eatenAt: string
}

export function newIdempotencyKey(): string {
  return `android-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

function createDraft(): CaptureDraft {
  return {
    topPhoto: '',
    anglePhoto: '',
    note: '',
    oil: null,
    scale: 'none',
    manualGrams: '',
    idempotencyKey: newIdempotencyKey(),
    eatenAt: new Date().toISOString(),
  }
}

let draft = createDraft()
const listeners = new Set<() => void>()

function emit(): void {
  for (const listener of listeners) listener()
}

export function getCaptureDraft(): CaptureDraft {
  return draft
}

export function updateCaptureDraft(patch: Partial<CaptureDraft>): void {
  draft = { ...draft, ...patch }
  emit()
}

/**
 * A new key must pin a new `eaten_at` too: the API hashes the payload, so a
 * retry with a fresh timestamp under the same key is a conflict.
 */
export function touchCaptureDraft(): void {
  draft = {
    ...draft,
    idempotencyKey: newIdempotencyKey(),
    eatenAt: new Date().toISOString(),
  }
  emit()
}

export function resetCaptureDraft(): void {
  draft = createDraft()
  emit()
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

export function useCaptureDraft(): CaptureDraft {
  return useSyncExternalStore(subscribe, getCaptureDraft)
}
