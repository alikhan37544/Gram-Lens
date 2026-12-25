import { Text, View } from 'nitro-ui-renderer'
import type { MealSummary } from '../api/types'
import { Badge, Pressable } from './ui'
import { colors, confidenceLabel, confidenceTone, formatRange, formatTime, roundForDisplay } from '../theme'
import { mealCategoryLabel } from '../lib/captureDraft'

export function MealCard({
  meal,
  hideCalories,
  onPress,
}: {
  meal: MealSummary
  hideCalories: boolean
  onPress: () => void
}) {
  const kcal = meal.totals?.kcal
  const tone = confidenceTone(meal.confidence)
  const draft = meal.status === 'review' || meal.status === 'processing'
  const category = mealCategoryLabel(meal.meal_category)
  const summary = meal.summary?.trim() ?? ''
  const title = meal.title || 'Meal'
  const countText =
    meal.item_count != null
      ? `${meal.item_count} item${meal.item_count === 1 ? '' : 's'}`
      : ''
  const meta = [category, formatTime(meal.eaten_at), countText].filter(Boolean).join(' · ')
  return (
    <Pressable
      onPress={onPress}
      layout={{ borderWidth: 1, padding: 15, gap: 8 }}
      style={{ background: colors.surface, borderColor: colors.line, cornerRadius: 20 }}
    >
      <View
        layout={{
          flexDirection: 'row',
          alignItems: 'flex-start',
          justifyContent: 'space-between',
          gap: 10,
        }}
      >
        <View layout={{ flex: 1, gap: 3 }}>
          <Text fontSize={17} fontWeight="bold" color={colors.ink} numberOfLines={2}>
            {title}
          </Text>
          <Text fontSize={12} color={colors.muted} numberOfLines={1}>
            {meta || 'Tap to review'}
          </Text>
          {summary && summary.toLowerCase() !== title.toLowerCase() ? (
            <Text fontSize={13} color={colors.inkSoft} numberOfLines={2} lineHeight={18}>
              {summary}
            </Text>
          ) : null}
        </View>
        <View layout={{ alignItems: 'flex-end', gap: 2 }}>
          {hideCalories ? (
            <Text fontSize={16} fontWeight="bold" color={colors.inkSoft}>
              Nutrition hidden
            </Text>
          ) : (
            <>
              <Text fontSize={24} fontWeight="bold" color={colors.brandStrong}>
                {String(roundForDisplay(kcal))}
              </Text>
              <Text fontSize={11} color={colors.muted}>
                kcal
              </Text>
            </>
          )}
        </View>
      </View>
      <View
        layout={{ flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', gap: 6 }}
      >
        {draft ? <Badge label="Draft" tone="accent" /> : null}
        <Badge label={confidenceLabel(meal.confidence)} tone={tone} />
        {!hideCalories && meal.totals_range?.kcal ? (
          <Text fontSize={11} color={colors.muted}>
            {formatRange(meal.totals_range.kcal)}
          </Text>
        ) : null}
        {meal.totals ? (
          <Text fontSize={11} color={colors.muted}>
            {`P ${Math.round(meal.totals.protein_g)} · C ${Math.round(meal.totals.carb_g)} · F ${Math.round(meal.totals.fat_g)} g`}
          </Text>
        ) : null}
      </View>
    </Pressable>
  )
}
