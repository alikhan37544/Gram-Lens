import { useSyncExternalStore } from 'react'
import type { MealCategory, OilLevel, ScaleMode } from '../api/types'

/**
 * The capture draft lives outside the screen component so a tab switch does
 * not throw away a picked photo, the note, oil, scale, or the idempotency
 * identity of the upload. NitroUI has no `display: none`, so the tab panes
 * unmount; this store is the smallest way to keep intent.
 *
 * Photos are a list because the API takes evidence roles, not "more angles =
 * better": one top-down is the default, and 45°/scale/label are optional
 * close-ups. This client keeps one photo per role (up to 4); the server cap is 8.
 */
export type EvidenceRole = 'top_down' | 'angle_45' | 'scale' | 'label'

export type DraftPhoto = {
  path: string
  role: EvidenceRole
}

export const MEAL_CATEGORIES: { value: MealCategory; label: string }[] = [
  { value: 'breakfast', label: 'Breakfast' },
  { value: 'lunch', label: 'Lunch' },
  { value: 'dinner', label: 'Dinner' },
  { value: 'snack', label: 'Snacks' },
]

/** Same boundaries as the API: 5–11 breakfast, 11–16 lunch, 16–19 snack, then dinner/snack. */
export function inferMealCategory(date: Date = new Date()): MealCategory {
  const hour = date.getHours()
  if (hour >= 5 && hour < 11) return 'breakfast'
  if (hour >= 11 && hour < 16) return 'lunch'
  if (hour >= 16 && hour < 19) return 'snack'
  if (hour >= 19) return 'dinner'
  return 'snack'
}

export function isMealCategory(value: unknown): value is MealCategory {
  return (
    value === 'breakfast' ||
    value === 'lunch' ||
    value === 'dinner' ||
    value === 'snack'
  )
}

export function mealCategoryFrom(
  value: unknown,
  eatenAt?: string | null,
): MealCategory {
  if (isMealCategory(value)) return value
  if (eatenAt) {
    const date = new Date(eatenAt)
    if (!Number.isNaN(date.getTime())) return inferMealCategory(date)
  }
  return 'snack'
}

export function mealCategoryLabel(value: string | null | undefined): string {
  return MEAL_CATEGORIES.find((category) => category.value === value)?.label ?? ''
}

export function helpingsText(value: number): string {
  const safe = Math.max(0.25, value || 1)
  const number = Number.isInteger(safe) ? String(safe) : String(Number(safe.toFixed(1)))
  return `${number} ${safe <= 1 ? 'helping' : 'helpings'}`
}

export type CaptureDraft = {
  /** Order matters only for display; the role decides what the model does. */
  photos: DraftPhoto[]
  note: string
  mealCategory: MealCategory
  /** False until the user taps a category chip; otherwise the server infers it. */
  mealCategoryTouched: boolean
  /** null means "follow the profile oil default". */
  oil: OilLevel | null
  scale: ScaleMode
  manualGrams: string
  idempotencyKey: string
  eatenAt: string
}

export const EVIDENCE_ROLES: { role: EvidenceRole; label: string; hint: string }[] = [
  { role: 'angle_45', label: '45° angle', hint: 'Height, layers, hidden base' },
  { role: 'scale', label: 'Scale', hint: 'Readable weight' },
  { role: 'label', label: 'Label', hint: 'Packaged nutrition panel' },
]

export function photoFor(draft: CaptureDraft, role: EvidenceRole): DraftPhoto | undefined {
  return draft.photos.find((photo) => photo.role === role)
}

export function topPhoto(draft: CaptureDraft): string {
  return photoFor(draft, 'top_down')?.path ?? ''
}

/** Replaces the photo for a role, or adds it. Keeps top-down first. */
export function withPhoto(draft: CaptureDraft, photo: DraftPhoto): CaptureDraft {
  const others = draft.photos.filter((entry) => entry.role !== photo.role)
  const photos =
    photo.role === 'top_down'
      ? [photo, ...others.filter((entry) => entry.role !== 'top_down')]
      : [...others, photo]
  return { ...draft, photos }
}

export function withoutRole(draft: CaptureDraft, role: EvidenceRole): CaptureDraft {
  return { ...draft, photos: draft.photos.filter((photo) => photo.role !== role) }
}

export function newIdempotencyKey(): string {
  return `android-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`
}

function createDraft(): CaptureDraft {
  return {
    photos: [],
    note: '',
    mealCategory: inferMealCategory(),
    mealCategoryTouched: false,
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
