import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  GestureRecognizerState,
  PanGestureRecognizer,
  Text,
  TextInput,
  View,
  type ViewRef,
} from 'nitro-ui-renderer'
import type { StackNavigationProp } from 'nitro-ui-navigation'
import { GramLensNative } from 'app-gramlensnative'
import { ApiError, deleteMeal, getMeal, patchMeal, repeatMeal } from '../api/client'
import type { Meal, MealCategory, MealItem, MealItemPatch, OilLevel } from '../api/types'
import { useApp } from '../state/AppContext'
import {
  Badge,
  Button,
  Card,
  Chip,
  Disclaimer,
  Header,
  Notice,
  Page,
  Pressable,
  ProgressBar,
  SectionTitle,
} from '../components/ui'
import {
  colors,
  confidenceLabel,
  confidenceTone,
  formatGrams,
  formatRange,
  roundForDisplay,
} from '../theme'
import {
  MEAL_CATEGORIES,
  helpingsText,
  mealCategoryFrom,
  mealCategoryLabel,
} from '../lib/captureDraft'
import type { RootStackParamList } from '../navigation'

type Navigation = StackNavigationProp<RootStackParamList, 'Review'>

const native = new GramLensNative()

const oilLevels: { value: OilLevel; label: string }[] = [
  { value: 'light', label: 'Light' },
  { value: 'standard', label: 'Standard' },
  { value: 'rich', label: 'Rich' },
]

const HELPING_CHOICES = [1, 1.5, 2, 3]

function baseHelpings(item: MealItem): number {
  return typeof item.helpings === 'number' && item.helpings > 0 ? item.helpings : 1
}

function isUnresolved(item: MealItem): boolean {
  return item.flags?.includes('unresolved') || !item.per_100g
}

function summaryFromItems(rows: { name: string; helpings: number }[]): string {
  const parts: string[] = []
  for (const row of rows) {
    const name = row.name.trim()
    if (!name) continue
    parts.push(
      Math.abs(row.helpings - 1) > 0.05 ? `${helpingsText(row.helpings)} of ${name}` : name,
    )
  }
  if (parts.length === 0) return ''
  if (parts.length > 6) {
    return `${parts.slice(0, 5).join(', ')} and ${parts.length - 5} more`
  }
  if (parts.length === 1) return parts[0]
  if (parts.length === 2) return `${parts[0]} and ${parts[1]}`
  return `${parts.slice(0, -1).join(', ')} and ${parts[parts.length - 1]}`
}

function itemConfidence(item: MealItem): number {
  return item.confidence ?? 0
}

function previewKcal(item: MealItem, grams: number): number {
  if (!item.per_100g) return 0
  const fraction = item.eaten_fraction || 1
  const ratio = item.grams > 0 ? grams / item.grams : 0
  return (
    (grams * fraction * item.per_100g.energy_kcal) / 100 +
    (item.oil_delta_g ?? 0) * ratio * 9
  )
}

/**
 * Portion bounds come from the photo estimate's range, so 5 g ghee and a
 * 1.2 kg biryani are both reachable. Without a range, fall back to 1–2000 g.
 */
function sliderBounds(item: MealItem, grams: number): { min: number; max: number } {
  const range = item.grams_range
  const min = range ? Math.max(1, Math.floor(range[0] * 0.5)) : 1
  const max = range ? Math.min(5000, Math.ceil(range[1] * 2)) : 2000
  return { min, max: Math.max(max, Math.ceil(grams), min + 10) }
}

function GramSlider({
  value,
  onChange,
  min = 1,
  max = 2000,
}: {
  value: number
  onChange: (value: number) => void
  min?: number
  max?: number
}) {
  const trackRef = useRef<ViewRef>(null)
  const valueRef = useRef(value)
  const startRef = useRef(value)
  const onChangeRef = useRef(onChange)
  valueRef.current = value
  onChangeRef.current = onChange

  const pan = useMemo(() => {
    const recognizer = new PanGestureRecognizer()
    recognizer.onPan = (gesture, view) => {
      if (gesture.state === GestureRecognizerState.Began) {
        startRef.current = valueRef.current
        return
      }
      if (
        gesture.state !== GestureRecognizerState.Changed &&
        gesture.state !== GestureRecognizerState.Ended
      ) {
        return
      }
      const width = trackRef.current?.getFrame().width ?? 0
      if (width <= 0) return
      const translation = gesture.translation(view)
      const delta = (translation.x / width) * (max - min)
      const next = Math.round((startRef.current + delta) / 5) * 5
      onChangeRef.current(Math.max(min, Math.min(max, next)))
    }
    return recognizer
  }, [max, min])

  const percent = Math.max(0, Math.min(100, ((value - min) / (max - min)) * 100))

  return (
    <View layout={{ gap: 4 }}>
      <View
        ref={trackRef}
        layout={{ height: 44, justifyContent: 'center' }}
        gestureRecognizers={[pan]}
      >
        <View
          layout={{ height: 8, overflow: 'hidden' }}
          style={{ background: colors.surface3, cornerRadius: 999 }}
        />
        <View
          layout={{
            position: 'absolute',
            width: 26,
            height: 26,
            top: 9,
            left: `${percent}%`,
            marginLeft: -13,
            borderWidth: 3,
          }}
          style={{ background: colors.brand, borderColor: colors.surface, cornerRadius: 999 }}
        />
      </View>
      <View
        layout={{
          flexDirection: 'row',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 8,
        }}
      >
        <Button label="−10 g" variant="secondary" compact fullWidth={false} onPress={() => onChange(Math.max(min, value - 10))} />
        <Text fontSize={17} fontWeight="bold" color={colors.ink} textAlign="center">
          {formatGrams(value)} g
        </Text>
        <Button label="+10 g" variant="secondary" compact fullWidth={false} onPress={() => onChange(Math.min(max, value + 10))} />
      </View>
    </View>
  )
}

function ItemCard({
  item,
  hideCalories,
  grams,
  helpings,
  expanded,
  onToggle,
  onGrams,
  onHelpings,
  onRemove,
}: {
  item: MealItem
  hideCalories: boolean
  grams: number
  helpings: number
  expanded: boolean
  onToggle: () => void
  onGrams: (grams: number) => void
  onHelpings: (helpings: number) => void
  onRemove: () => void
}) {
  const confidence = itemConfidence(item)
  const tone = confidenceTone(confidence)
  const unresolved = isUnresolved(item)
  const shownKcal = previewKcal(item, grams)
  const changed = Math.abs(grams - item.grams) > 0.01
  const bounds = sliderBounds(item, grams)
  const perHelping = grams / Math.max(helpings, 0.25)

  return (
    <Card layout={{ gap: 10, padding: 15 }}>
      <Pressable onPress={onToggle} layout={{ gap: 6 }}>
        <View
          layout={{
            flexDirection: 'row',
            alignItems: 'flex-start',
            justifyContent: 'space-between',
            gap: 10,
          }}
        >
          <View layout={{ flex: 1, gap: 2 }}>
            <Text fontSize={17} fontWeight="bold" color={colors.ink} numberOfLines={2}>
              {item.name}
            </Text>
            <Text fontSize={12} color={colors.muted}>
              {formatGrams(grams)} g
              {Math.abs(helpings - 1) > 0.001 ? ` · ${helpingsText(helpings)}` : ''}
              {item.unit ? ` · ${item.unit}` : ''}
              {item.brand ? ` · ${item.brand}` : ''}
            </Text>
          </View>
          <View layout={{ alignItems: 'flex-end', gap: 1 }}>
            {hideCalories ? (
              <Text fontSize={14} fontWeight="bold" color={colors.inkSoft}>
                hidden
              </Text>
            ) : (
              <>
                <Text fontSize={19} fontWeight="bold" color={colors.ink}>
                  {String(roundForDisplay(shownKcal))}
                </Text>
                <Text fontSize={10} color={colors.muted}>
                  kcal{changed ? ' est.' : ''}
                </Text>
              </>
            )}
          </View>
        </View>
        <View layout={{ flexDirection: 'row', flexWrap: 'wrap', gap: 5 }}>
          <Badge label={confidenceLabel(confidence)} tone={tone} />
          {unresolved ? <Badge label="No match yet" tone="low" /> : null}
          {item.source_label ? <Badge label={item.source_label} tone="neutral" /> : null}
          {item.oil_delta_g && item.oil_delta_g > 0 ? (
            <Badge label={`+${formatGrams(item.oil_delta_g)} g oil`} tone="accent" />
          ) : null}
        </View>
      </Pressable>

      {expanded ? (
        <View layout={{ gap: 12, marginTop: 2 }}>
          <View
            layout={{ height: 1 }}
            style={{ background: colors.line }}
          />
          <View layout={{ gap: 2 }}>
            <Text fontSize={12} fontWeight="bold" color={colors.inkSoft}>
              Portion
            </Text>
            <Text fontSize={11} color={colors.muted}>
              {item.grams_range
                ? `Photo estimate ${formatGrams(item.grams_range[0])}–${formatGrams(item.grams_range[1])} g`
                : `Photo estimate ${formatGrams(item.grams)} g`}
            </Text>
          </View>
          <View layout={{ gap: 6 }}>
            <Text fontSize={12} color={colors.inkSoft}>
              {`${helpingsText(helpings)} · ${formatGrams(perHelping)} g each`}
            </Text>
            <View layout={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {HELPING_CHOICES.map((choice) => (
                <Chip
                  key={choice}
                  label={String(choice)}
                  selected={Math.abs(helpings - choice) < 0.001}
                  onPress={() => onHelpings(choice)}
                />
              ))}
            </View>
          </View>
          <GramSlider value={grams} onChange={onGrams} min={bounds.min} max={bounds.max} />
          {item.evidence ? (
            <View
              layout={{ borderWidth: 1, padding: 10 }}
              style={{ background: colors.surface2, borderColor: colors.line, cornerRadius: 12 }}
            >
              <Text fontSize={11} fontWeight="bold" color={colors.muted}>
                Why this estimate
              </Text>
              <Text fontSize={12} color={colors.inkSoft} lineHeight={17} layout={{ marginTop: 3 }}>
                {item.evidence}
              </Text>
            </View>
          ) : null}
          {item.kcal_range && !hideCalories ? (
            <Text fontSize={11} color={colors.muted}>
              Estimate range {formatRange(item.kcal_range)}
            </Text>
          ) : null}
          <Button label="Remove item" variant="danger" compact onPress={onRemove} />
        </View>
      ) : (
        <Text fontSize={11} fontWeight="bold" color={colors.brand}>
          Tap to adjust portion
        </Text>
      )}
    </Card>
  )
}

export function ReviewScreen({
  navigation,
  route,
}: {
  navigation: Navigation
  route: { params: RootStackParamList['Review'] }
}) {
  const { mealId } = route.params
  const { hideCalories, bumpData, setMainTab } = useApp()
  const [meal, setMeal] = useState<Meal | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [grams, setGrams] = useState<Record<string, number>>({})
  const [helpings, setHelpings] = useState<Record<string, number>>({})
  const [mealCategory, setMealCategory] = useState<MealCategory>('snack')
  const [oil, setOil] = useState<OilLevel>('standard')
  const [noteDraft, setNoteDraft] = useState('')
  const [showDetails, setShowDetails] = useState(false)
  const [saving, setSaving] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [repeating, setRepeating] = useState(false)
  const processing = meal?.status === 'processing'

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const next = await getMeal(mealId)
      setMeal(next)
      setOil((next.oil_level as OilLevel) ?? 'standard')
      setNoteDraft(next.note ?? '')
      setMealCategory(mealCategoryFrom(next.meal_category, next.eaten_at))
      const nextGrams: Record<string, number> = {}
      const nextHelpings: Record<string, number> = {}
      for (const item of next.items) {
        nextGrams[item.id] = item.grams
        nextHelpings[item.id] = baseHelpings(item)
      }
      setGrams(nextGrams)
      setHelpings(nextHelpings)
      const firstUncertain = next.items.find((item) => itemConfidence(item) < 0.82)
      setExpandedId(firstUncertain?.id ?? null)
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not load this meal.')
    } finally {
      setLoading(false)
    }
  }, [mealId])

  useEffect(() => {
    void load()
  }, [load])

  // A processing job replaces every item when it finishes, so the editor is
  // read-only until the draft is ready. Poll instead of letting edits vanish.
  useEffect(() => {
    if (!processing) return
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | null = null
    async function tick() {
      try {
        const next = await getMeal(mealId)
        if (cancelled) return
        if (next.status !== 'processing') {
          await load()
          return
        }
        timer = setTimeout(tick, 2000)
      } catch {
        if (!cancelled) timer = setTimeout(tick, 5000)
      }
    }
    timer = setTimeout(tick, 2000)
    return () => {
      cancelled = true
      if (timer) clearTimeout(timer)
    }
  }, [processing, mealId, load])

  function changeHelpings(item: MealItem, nextHelpings: number) {
    const clamped = Math.max(0.25, Math.min(20, nextHelpings))
    const currentHelpings = helpings[item.id] ?? baseHelpings(item)
    const currentGrams = grams[item.id] ?? item.grams
    const perHelping = currentGrams / Math.max(currentHelpings, 0.25)
    setHelpings({ ...helpings, [item.id]: clamped })
    setGrams({
      ...grams,
      [item.id]: Math.round(perHelping * clamped * 10) / 10,
    })
  }

  async function save() {
    if (!meal) return
    setSaving(true)
    setError('')
    try {
      const items: MealItemPatch[] = meal.items.flatMap((item) => {
        const nextGrams = grams[item.id] ?? item.grams
        const base = baseHelpings(item)
        const nextHelpings = helpings[item.id] ?? base
        const patch: MealItemPatch = { id: item.id }
        let changed = false
        const helpingsChanged = Math.abs(nextHelpings - base) > 0.001
        if (Math.abs(nextGrams - item.grams) > 0.01) {
          patch.grams = Math.round(nextGrams * 10) / 10
          changed = true
        }
        if (helpingsChanged) {
          patch.helpings = nextHelpings
          changed = true
          const expected = item.grams * (nextHelpings / Math.max(base, 0.25))
          if (Math.abs(nextGrams - expected) <= Math.max(0.75, expected * 0.01)) {
            // Let the server scale grams and the original range together.
            delete patch.grams
          } else if (patch.grams === undefined) {
            patch.grams = Math.round(nextGrams * 10) / 10
          }
        }
        return changed ? [patch] : []
      })
      const updated = await patchMeal(meal.id, {
        oil_level: oil,
        meal_category: mealCategory,
        // An empty string clears the note; undefined would leave it untouched.
        note: noteDraft.trim(),
        items,
      })
      setMeal(updated)
      bumpData()
      setMainTab('today')
      navigation.popTo('Main')
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not save this meal. Your edits are still here.')
    } finally {
      setSaving(false)
    }
  }

  async function removeItem(itemId: string) {
    if (!meal) return
    setSaving(true)
    try {
      const updated = await patchMeal(meal.id, { items: [{ id: itemId, remove: true }] })
      setMeal(updated)
      bumpData()
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not remove the item.')
    } finally {
      setSaving(false)
    }
  }

  async function removeMeal() {
    if (!meal) return
    const confirmed = await native.confirm(
      'Delete this meal?',
      'The meal, items, and photos will be removed from your GramLens data.',
      'Delete meal',
    )
    if (!confirmed) return
    setDeleting(true)
    try {
      await deleteMeal(meal.id)
      bumpData()
      setMainTab('today')
      navigation.popTo('Main')
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not delete the meal.')
    } finally {
      setDeleting(false)
    }
  }

  async function logAgain() {
    if (!meal) return
    setRepeating(true)
    setError('')
    try {
      const copy = await repeatMeal(meal.id)
      bumpData()
      navigation.replace('Review', { mealId: copy.id })
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not log this meal again.')
    } finally {
      setRepeating(false)
    }
  }

  const items = useMemo(
    () => (meal ? [...meal.items].sort((a, b) => itemConfidence(a) - itemConfidence(b)) : []),
    [meal],
  )

  const liveSummary = useMemo(() => {
    if (!meal) return ''
    return summaryFromItems(
      meal.items.map((item) => ({
        name: item.name,
        helpings: helpings[item.id] ?? baseHelpings(item),
      })),
    )
  }, [meal, helpings])

  const unresolvedItems = useMemo(
    () => (meal ? meal.items.filter(isUnresolved) : []),
    [meal],
  )

  if (loading && !meal) {
    return (
      <Page bottomPadding={40}>
        <Header kicker="Review" title="Loading meal…" />
        <ProgressBar progress={0.4} />
      </Page>
    )
  }

  if (!meal) {
    return (
      <Page bottomPadding={40}>
        <Header kicker="Review" title="Meal unavailable" />
        <Notice tone="danger">{error || 'This meal could not be loaded.'}</Notice>
        <View layout={{ marginTop: 16 }}>
          <Button label="Go to today" onPress={() => navigation.popTo('Main')} />
        </View>
      </Page>
    )
  }

  if (processing) {
    return (
      <Page bottomPadding={40}>
        <Header
          kicker="Review"
          title={meal.title || 'Your meal'}
          subtitle="Still analyzing."
        />
        <Card layout={{ gap: 12 }} tone="tint">
          <ProgressBar progress={0.6} />
          <Text fontSize={13} color={colors.inkSoft} lineHeight={19}>
            Matching dishes and estimating portions. This screen updates when it's ready.
          </Text>
        </Card>
        <View layout={{ marginTop: 18 }}>
          <Button
            label="Back to today"
            variant="secondary"
            onPress={() => {
              setMainTab('today')
              navigation.popTo('Main')
            }}
          />
        </View>
        <Disclaimer />
      </Page>
    )
  }

  const confidence = meal.confidence ?? 0
  const totalRange = meal.totals_range?.kcal
  const baseCategory = mealCategoryFrom(meal.meal_category, meal.eaten_at)
  const dirty =
    oil !== ((meal.oil_level as OilLevel) ?? 'standard') ||
    mealCategory !== baseCategory ||
    noteDraft.trim() !== (meal.note ?? '').trim() ||
    meal.items.some((item) => {
      const nextGrams = grams[item.id] ?? item.grams
      const nextHelpings = helpings[item.id] ?? baseHelpings(item)
      return (
        Math.abs(nextGrams - item.grams) > 0.01 ||
        Math.abs(nextHelpings - baseHelpings(item)) > 0.001
      )
    })
  const summarySentence = liveSummary || meal.summary?.trim() || meal.title || 'Meal'
  const unresolvedNames = unresolvedItems.map((item) => item.name).filter(Boolean)
  const unresolvedText =
    unresolvedNames.length > 2
      ? `${unresolvedNames.slice(0, 2).join(', ')} +${unresolvedNames.length - 2} more`
      : unresolvedNames.join(', ')

  return (
    <Page bottomPadding={48}>
      <Header
        kicker={`Review · ${meal.status === 'review' ? 'draft' : meal.status}`}
        title={meal.title || 'Your meal'}
        subtitle={`${items.length} item${items.length === 1 ? '' : 's'} · ${confidenceLabel(confidence)}`}
      />

      {error ? (
        <View layout={{ marginBottom: 12 }}>
          <Notice tone="danger">{error}</Notice>
        </View>
      ) : null}

      <View layout={{ marginBottom: 12, gap: 6 }}>
        <Text fontSize={12} fontWeight="bold" color={colors.inkSoft}>
          Meal
        </Text>
        <View layout={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {MEAL_CATEGORIES.map((category) => (
            <Chip
              key={category.value}
              label={category.label}
              selected={mealCategory === category.value}
              onPress={() => setMealCategory(category.value)}
            />
          ))}
        </View>
      </View>

      <Card layout={{ gap: 12 }} tone="tint">
        <Text fontSize={16} fontWeight="bold" color={colors.ink} lineHeight={22}>
          {summarySentence}
        </Text>
        <View
          layout={{
            flexDirection: 'row',
            alignItems: 'flex-start',
            justifyContent: 'space-between',
            gap: 10,
          }}
        >
          <View layout={{ flex: 1, gap: 2 }}>
            <Text fontSize={11} fontWeight="bold" color={colors.brandStrong}>
              {`${mealCategoryLabel(mealCategory) || 'Meal'} · estimated total`.toUpperCase()}
            </Text>
            {hideCalories ? (
              <Text fontSize={28} fontWeight="bold" color={colors.ink}>
                Nutrition hidden
              </Text>
            ) : (
              <View layout={{ flexDirection: 'row', alignItems: 'flex-end', gap: 6 }}>
                <Text fontSize={40} fontWeight="bold" color={colors.ink} lineHeight={42}>
                  {String(roundForDisplay(meal.totals.kcal))}
                </Text>
                <Text fontSize={13} color={colors.inkSoft} layout={{ paddingBottom: 6 }}>
                  kcal
                </Text>
              </View>
            )}
            {!hideCalories && totalRange ? (
              <Text fontSize={12} color={colors.inkSoft}>
                Likely {formatRange(totalRange)}
              </Text>
            ) : null}
          </View>
          <Badge label={confidenceLabel(confidence)} tone={confidenceTone(confidence)} />
        </View>

        <View layout={{ flexDirection: 'row', gap: 14, flexWrap: 'wrap' }}>
          <Text fontSize={12} color={colors.inkSoft}>
            {`P ${Math.round(meal.totals.protein_g)} g`}
          </Text>
          <Text fontSize={12} color={colors.inkSoft}>
            {`C ${Math.round(meal.totals.carb_g)} g`}
          </Text>
          <Text fontSize={12} color={colors.inkSoft}>
            {`F ${Math.round(meal.totals.fat_g)} g`}
          </Text>
          {meal.totals.fiber_g ? (
            <Text fontSize={12} color={colors.inkSoft}>
              {`Fiber ${Math.round(meal.totals.fiber_g)} g`}
            </Text>
          ) : null}
          {meal.totals.sodium_mg ? (
            <Text fontSize={12} color={colors.inkSoft}>
              {`Sodium ${Math.round(meal.totals.sodium_mg)} mg`}
            </Text>
          ) : null}
        </View>

        <View layout={{ height: 1 }} style={{ background: colors.line }} />

        <View layout={{ gap: 7 }}>
          <Text fontSize={12} fontWeight="bold" color={colors.inkSoft}>
            Oil and richness
          </Text>
          <View layout={{ flexDirection: 'row', gap: 6 }}>
            {oilLevels.map((level) => (
              <Chip
                key={level.value}
                label={level.label}
                selected={oil === level.value}
                onPress={() => setOil(level.value)}
              />
            ))}
          </View>
          <Text fontSize={11} color={colors.muted} lineHeight={16}>
            Extra oil beyond the recipe. Saving updates the totals.
          </Text>
        </View>
      </Card>

      {unresolvedItems.length > 0 ? (
        <View layout={{ marginTop: 12 }}>
          <Notice tone="warning">
            {unresolvedText ? `Quick check: ${unresolvedText}.` : 'Some items need a quick check.'}
          </Notice>
        </View>
      ) : null}

      {meal.status === 'saved' ? (
        <View layout={{ marginTop: 14 }}>
          <Button
            label={repeating ? 'Logging again…' : 'Log this again'}
            variant="secondary"
            disabled={saving || deleting || repeating}
            onPress={logAgain}
          />
        </View>
      ) : null}

      <SectionTitle>Items</SectionTitle>
      <View layout={{ gap: 10 }}>
        {items.map((item) => (
          <ItemCard
            key={item.id}
            item={item}
            hideCalories={hideCalories}
            grams={grams[item.id] ?? item.grams}
            helpings={helpings[item.id] ?? baseHelpings(item)}
            expanded={expandedId === item.id}
            onToggle={() => setExpandedId((current) => (current === item.id ? null : item.id))}
            onGrams={(next) => setGrams((current) => ({ ...current, [item.id]: next }))}
            onHelpings={(next) => changeHelpings(item, next)}
            onRemove={() => removeItem(item.id)}
          />
        ))}
      </View>

      <SectionTitle>Note</SectionTitle>
      <TextInput
        multiline
        defaultValue={noteDraft}
        placeholder="Optional: how it was cooked or what you changed"
        onTextChanged={(change) => setNoteDraft(change.text)}
        layout={{ minHeight: 84, padding: 13, borderWidth: 1 }}
        style={{ background: colors.surface, borderColor: colors.lineStrong, cornerRadius: 14 }}
      />

      <View layout={{ marginTop: 18, gap: 10 }}>
        <Button
          label={saving ? 'Saving…' : dirty ? 'Save meal' : 'Save'}
          onPress={save}
          disabled={saving || deleting || repeating}
        />
        <Button
          label="Back to today"
          variant="secondary"
          compact
          disabled={saving || deleting || repeating}
          onPress={() => {
            setMainTab('today')
            navigation.popTo('Main')
          }}
        />
      </View>

      <View layout={{ marginTop: 22 }}>
        <Card layout={{ gap: 8 }} tone="soft">
          <Pressable
            onPress={() => setShowDetails((current) => !current)}
            layout={{
              flexDirection: 'row',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 10,
            }}
          >
            <Text fontSize={12} fontWeight="bold" color={colors.inkSoft}>
              About this estimate
            </Text>
            <Text fontSize={12} fontWeight="bold" color={colors.brand}>
              {showDetails ? 'Hide' : 'Details'}
            </Text>
          </Pressable>
          {showDetails ? (
            <>
              <Text fontSize={11} color={colors.muted} lineHeight={17}>
                {meal.provider ? `Provider ${meal.provider}` : 'No new analysis'}
                {meal.model ? ` · ${meal.model}` : ''}
                {meal.fallback_used ? ' · fallback provider used' : ''}
                {typeof meal.latency_ms === 'number' ? ` · ${(meal.latency_ms / 1000).toFixed(1)} s` : ''}
              </Text>
              <Text fontSize={11} color={colors.muted} lineHeight={17}>
                Ranges widen when portion or oil is unclear.
              </Text>
            </>
          ) : null}
        </Card>
      </View>

      <View layout={{ marginTop: 18 }}>
        <Button
          label={deleting ? 'Deleting…' : 'Delete this meal'}
          variant="danger"
          compact
          disabled={saving || deleting}
          onPress={removeMeal}
        />
      </View>

      <Disclaimer />
    </Page>
  )
}
