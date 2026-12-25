import { useEffect, useState } from 'react'
import { Image, Text, TextInput, View } from 'nitro-ui-renderer'
import { ImageFactory, type Image as ImageAsset } from 'nitro-ui-renderer/hybrids'
import type { StackNavigationProp } from 'nitro-ui-navigation'
import { GramLensNative } from 'app-gramlensnative'
import { analyzeMeal, ApiError } from '../api/client'
import type { AnalyzeResponse, OilLevel, ScaleMode } from '../api/types'
import { useApp } from '../state/AppContext'
import {
  Button,
  Chip,
  Disclaimer,
  Field,
  Header,
  Icon,
  Notice,
  Page,
  Pressable,
} from '../components/ui'
import {
  EVIDENCE_ROLES,
  MEAL_CATEGORIES,
  getCaptureDraft,
  photoFor,
  resetCaptureDraft,
  topPhoto,
  touchCaptureDraft,
  updateCaptureDraft,
  useCaptureDraft,
  withPhoto,
  withoutRole,
  type CaptureDraft,
  type EvidenceRole,
} from '../lib/captureDraft'
import { colors, radius } from '../theme'
import type { RootStackParamList } from '../navigation'
import captureIcon from '../assets/icons/capture.svg'

type Navigation = StackNavigationProp<RootStackParamList, 'Main'>

const native = new GramLensNative()

const oilOptions: { value: OilLevel; label: string; detail: string }[] = [
  { value: 'light', label: 'Home light', detail: 'Little extra oil' },
  { value: 'standard', label: 'Standard', detail: 'Usual home cooking' },
  { value: 'rich', label: 'Restaurant heavy', detail: 'Rich gravy or deep-fried' },
]

const scaleOptions: { value: ScaleMode; label: string }[] = [
  { value: 'none', label: 'No scale' },
  { value: 'auto', label: 'Scale visible' },
  { value: 'manual', label: 'Type weight' },
]

function dropFile(path: string): void {
  if (!path) return
  void native.deletePhoto(path).catch(() => undefined)
}

export function CaptureScreen({ navigation }: { navigation: Navigation }) {
  const { profile, bumpData, setMainTab } = useApp()
  const draft = useCaptureDraft()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [topPreview, setTopPreview] = useState<ImageAsset | null>(null)

  const profileOil = (profile?.oil_default as OilLevel | undefined) ?? 'standard'
  const oil = draft.oil ?? profileOil
  const mainPhoto = topPhoto(draft)

  // A tab switch unmounts this screen, so the preview is reloaded from the
  // draft path instead of being kept in component state.
  useEffect(() => {
    const path = mainPhoto
    if (!path) {
      setTopPreview(null)
      return
    }
    let cancelled = false
    ImageFactory.loadFromFileAsync(path)
      .then((image) => {
        if (!cancelled) setTopPreview(image)
      })
      .catch(() => {
        if (!cancelled) setTopPreview(null)
      })
    return () => {
      cancelled = true
    }
  }, [mainPhoto])

  function noteChange(patch: Partial<CaptureDraft>) {
    updateCaptureDraft(patch)
    touchCaptureDraft()
  }

  async function pick(role: EvidenceRole) {
    setError('')
    setNotice('')
    try {
      const path = await native.pickPhoto()
      if (!path) return
      const previous = photoFor(getCaptureDraft(), role)?.path
      noteChange(withPhoto(getCaptureDraft(), { path, role }))
      if (previous && previous !== path) dropFile(previous)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not open the photo picker.')
    }
  }

  function removePhoto(role: EvidenceRole) {
    const previous = photoFor(getCaptureDraft(), role)?.path
    noteChange(withoutRole(getCaptureDraft(), role))
    if (previous) dropFile(previous)
  }

  async function submit() {
    const current = getCaptureDraft()
    if (!topPhoto(current)) {
      setError('Add a photo of the plate first.')
      return
    }
    setBusy(true)
    setError('')
    setNotice('')
    const grams = Number.parseFloat(current.manualGrams.replace(',', '.'))
    const payload = (source: CaptureDraft) => ({
      photos: source.photos.map((photo) => ({ path: photo.path, role: photo.role })),
      note: source.note,
      oilLevel: oil,
      scaleMode: source.scale,
      manualGrams: source.scale === 'manual' && Number.isFinite(grams) ? grams : null,
      idempotencyKey: source.idempotencyKey,
      eatenAt: source.eatenAt,
      mealCategory: source.mealCategoryTouched ? source.mealCategory : undefined,
    })
    try {
      let result: AnalyzeResponse
      try {
        result = await analyzeMeal(payload(current))
      } catch (caught) {
        if (!(caught instanceof ApiError) || caught.code !== 'idempotency_conflict') throw caught
        // The previous POST may have succeeded server-side. A fresh key and a
        // fresh eaten_at create a new idempotency identity, so one retry works.
        touchCaptureDraft()
        setNotice('First try may have reached the server. Trying again…')
        result = await analyzeMeal(payload(getCaptureDraft()))
      }
      const paths = current.photos.map((photo) => photo.path).filter(Boolean)
      resetCaptureDraft()
      for (const path of paths) dropFile(path)
      bumpData()
      navigation.navigate('Processing', { jobId: result.job_id, mealId: result.meal_id })
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : 'Upload failed. Your photo and note are still here — try again.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <Page>
      <Header
        kicker="Photo first"
        title="Log a meal"
        subtitle="One photo of the plate is enough."
      />

      {error ? (
        <View layout={{ marginBottom: 12 }}>
          <Notice tone="danger">{error}</Notice>
        </View>
      ) : null}

      {notice ? (
        <View layout={{ marginBottom: 12 }}>
          <Notice>{notice}</Notice>
        </View>
      ) : null}

      <View layout={{ gap: 10 }}>
        <Pressable
          onPress={() => pick('top_down')}
          layout={{
            borderWidth: 1.5,
            minHeight: mainPhoto ? 132 : 190,
            padding: 20,
            alignItems: 'center',
            justifyContent: 'center',
            gap: 10,
          }}
          style={{
            background: mainPhoto ? colors.brandSoft : colors.surface,
            borderColor: mainPhoto ? colors.brand : colors.lineStrong,
            cornerRadius: radius.xl,
          }}
        >
          {mainPhoto ? (
            <>
              {topPreview ? (
                <View
                  layout={{ alignSelf: 'stretch', height: 180, overflow: 'hidden' }}
                  style={{ background: colors.surface2, cornerRadius: radius.md }}
                >
                  <Image image={topPreview} resizeMode="cover" layout={{ flex: 1 }} />
                </View>
              ) : (
                <View
                  layout={{ width: 54, height: 54, alignItems: 'center', justifyContent: 'center' }}
                  style={{ background: colors.brand, cornerRadius: 16 }}
                >
                  <Icon source={captureIcon} size={26} tint={colors.brandInk} />
                </View>
              )}
              <Text fontSize={18} fontWeight="bold" color={colors.brandStrong}>
                Photo added
              </Text>
              <Text fontSize={12} color={colors.inkSoft} textAlign="center">
                Location data removed before upload.
              </Text>
              <Text fontSize={12} fontWeight="bold" color={colors.brand}>
                Tap to replace
              </Text>
            </>
          ) : (
            <>
              <View
                layout={{ width: 62, height: 62, alignItems: 'center', justifyContent: 'center' }}
                style={{ background: colors.brandSoft, cornerRadius: 20 }}
              >
                <Icon source={captureIcon} size={30} tint={colors.brand} />
              </View>
              <Text fontSize={19} fontWeight="bold" color={colors.ink} textAlign="center">
                Take or choose a photo
              </Text>
              <Text fontSize={13} color={colors.muted} textAlign="center" lineHeight={19}>
                Fit the whole plate in frame, looking straight down.
              </Text>
            </>
          )}
        </Pressable>

        {mainPhoto ? (
          <View layout={{ gap: 8 }}>
            <Text fontSize={11} color={colors.muted} lineHeight={16}>
              Add a close-up only if it helps.
            </Text>
            <View layout={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
              {EVIDENCE_ROLES.map((option) => {
                const saved = photoFor(draft, option.role)
                return (
                  <Chip
                    key={option.role}
                    label={saved ? `${option.label} ✓` : `Add ${option.label.toLowerCase()}`}
                    selected={Boolean(saved)}
                    onPress={() => pick(option.role)}
                  />
                )
              })}
            </View>
            {draft.photos.filter((photo) => photo.role !== 'top_down').length > 0 ? (
              <View layout={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
                {draft.photos
                  .filter((photo) => photo.role !== 'top_down')
                  .map((photo) => (
                    <Pressable
                      key={photo.role}
                      onPress={() => removePhoto(photo.role)}
                      layout={{ paddingVertical: 8, paddingHorizontal: 12, borderWidth: 1 }}
                      style={{
                        background: colors.surface,
                        borderColor: colors.lineStrong,
                        cornerRadius: 999,
                      }}
                    >
                      <Text fontSize={12} color={colors.inkSoft}>
                        {EVIDENCE_ROLES.find((option) => option.role === photo.role)?.label ??
                          photo.role}{' '}
                        · remove
                      </Text>
                    </Pressable>
                  ))}
              </View>
            ) : null}
          </View>
        ) : null}
      </View>

      <View layout={{ marginTop: 18, gap: 8 }}>
        <Text fontSize={13} fontWeight="bold" color={colors.inkSoft}>
          Meal
        </Text>
        <View layout={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {MEAL_CATEGORIES.map((category) => (
            <Chip
              key={category.value}
              label={category.label}
              selected={draft.mealCategory === category.value}
              onPress={() =>
                noteChange({ mealCategory: category.value, mealCategoryTouched: true })
              }
            />
          ))}
        </View>
      </View>

      <View layout={{ marginTop: 18 }}>
        <Field label="Note (optional)" help="Dish names, helpings, or how it was cooked.">
          <TextInput
            multiline
            defaultValue={draft.note}
            placeholder="Maa's dal, 1 katori; 2 rotis"
            onTextChanged={(change) => noteChange({ note: change.text })}
            layout={{ minHeight: 92, paddingHorizontal: 14, paddingTop: 12, paddingBottom: 12, borderWidth: 1 }}
            style={{ background: colors.surface, borderColor: colors.lineStrong, cornerRadius: 14 }}
          />
        </Field>
      </View>

      <View layout={{ marginTop: 18, gap: 8 }}>
        <Text fontSize={13} fontWeight="bold" color={colors.inkSoft}>
          Oil and richness
        </Text>
        <Text fontSize={12} color={colors.muted} lineHeight={17}>
          Extra oil beyond the recipe. You can adjust this later.
        </Text>
        <View layout={{ gap: 8 }}>
          {oilOptions.map((option) => {
            const active = oil === option.value
            return (
              <Pressable
                key={option.value}
                onPress={() => noteChange({ oil: option.value })}
                layout={{
                  borderWidth: 1,
                  paddingVertical: 12,
                  paddingHorizontal: 14,
                  flexDirection: 'row',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 10,
                }}
                style={{
                  background: active ? colors.brandSoft : colors.surface,
                  borderColor: active ? colors.brand : colors.line,
                  cornerRadius: 14,
                }}
              >
                <View>
                  <Text fontSize={14} fontWeight="bold" color={active ? colors.brandStrong : colors.ink}>
                    {option.label}
                  </Text>
                  <Text fontSize={11} color={colors.muted}>
                    {option.detail}
                  </Text>
                </View>
                <View
                  layout={{ width: 20, height: 20, borderWidth: 2 }}
                  style={{
                    borderColor: active ? colors.brand : colors.lineStrong,
                    background: active ? colors.brand : 'transparent',
                    cornerRadius: 999,
                  }}
                />
              </Pressable>
            )
          })}
        </View>
      </View>

      <View layout={{ marginTop: 18, gap: 8 }}>
        <Text fontSize={13} fontWeight="bold" color={colors.inkSoft}>
          Scale
        </Text>
        <View layout={{ flexDirection: 'row', flexWrap: 'wrap', gap: 8 }}>
          {scaleOptions.map((option) => (
            <Chip
              key={option.value}
              label={option.label}
              selected={draft.scale === option.value}
              onPress={() => noteChange({ scale: option.value })}
            />
          ))}
        </View>
        {draft.scale === 'manual' ? (
          <Field label="Weight on the scale (grams)" help="Optional.">
            <TextInput
              defaultValue={draft.manualGrams}
              placeholder="450"
              onTextChanged={(change) => noteChange({ manualGrams: change.text })}
              layout={{ height: 50, paddingHorizontal: 14, borderWidth: 1 }}
              style={{ background: colors.surface, borderColor: colors.lineStrong, cornerRadius: 14 }}
            />
          </Field>
        ) : null}
        <Text fontSize={11} color={colors.muted} lineHeight={16}>
          No scale? We'll estimate from the photo.
        </Text>
      </View>

      <View layout={{ marginTop: 20, gap: 10 }}>
        <Button
          label={busy ? 'Uploading…' : 'Analyze meal'}
          onPress={submit}
          disabled={busy || !mainPhoto}
        />
        <Button
          label="Back to today"
          variant="ghost"
          compact
          onPress={() => setMainTab('today')}
        />
      </View>

      <Disclaimer />
    </Page>
  )
}
