import { useCallback, useEffect, useState } from 'react'
import { Text, View } from 'nitro-ui-renderer'
import type { StackNavigationProp } from 'nitro-ui-navigation'
import { demoMeal, getToday, ApiError } from '../api/client'
import type { TodayResponse } from '../api/types'
import { useApp } from '../state/AppContext'
import { MealCard } from '../components/MealCard'
import {
  Button,
  Card,
  Disclaimer,
  EmptyState,
  Header,
  MacroBar,
  Notice,
  Page,
  Pressable,
  ProgressBar,
  SectionTitle,
} from '../components/ui'
import { colors, formatRange, roundForDisplay, space } from '../theme'
import type { RootStackParamList } from '../navigation'
import leaf from '../assets/icons/leaf.svg'
import { Icon } from '../components/ui'

type Navigation = StackNavigationProp<RootStackParamList, 'Main'>

const weekdays = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday']
const months = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
]

function todayLabel(): string {
  const now = new Date()
  return `${weekdays[now.getDay()]}, ${now.getDate()} ${months[now.getMonth()]}`
}

function greeting(): string {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

export function TodayScreen({ navigation }: { navigation: Navigation }) {
  const { user, profile, hideCalories, dataVersion, bumpData, setMainTab } = useApp()
  const [data, setData] = useState<TodayResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [demoBusy, setDemoBusy] = useState(false)

  const load = useCallback(async () => {
    setError('')
    try {
      const response = await getToday(user?.timezone ?? 'Asia/Kolkata')
      setData(response)
    } catch (caught) {
      const message =
        caught instanceof ApiError ? caught.message : 'Could not load today. Check the server.'
      setError(message)
    } finally {
      setLoading(false)
    }
  }, [user?.timezone])

  useEffect(() => {
    void load()
  }, [load, dataVersion])

  async function addDemo() {
    setDemoBusy(true)
    setError('')
    try {
      await demoMeal()
      bumpData()
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : 'Could not add the demo meal.')
    } finally {
      setDemoBusy(false)
    }
  }

  const goals = profile?.goals
  const goalKcal = goals?.kcal ?? goals?.energy_kcal ?? 0
  const goalProtein = goals?.protein_g ?? 0
  const totals = data?.totals
  const consumed = totals?.kcal ?? 0
  const remaining = goalKcal > 0 ? goalKcal - consumed : 0
  const progress = goalKcal > 0 ? consumed / goalKcal : 0
  const meals = data?.meals ?? []

  return (
    <Page>
      <Header
            kicker={todayLabel()}
            title={greeting()}
            subtitle={
              hideCalories
                ? 'Calories are hidden. Your estimates are still recorded.'
                : 'A calm record of what you ate, with the uncertainty left visible.'
            }
            right={
              <Pressable
                onPress={() => {
                  setLoading(true)
                  void load()
                }}
                layout={{ padding: 8, minWidth: 48, alignItems: 'flex-end' }}
              >
                <Text fontSize={12} fontWeight="bold" color={colors.brand}>
                  Refresh
                </Text>
              </Pressable>
            }
          />

          {error ? (
            <View layout={{ marginBottom: 12 }}>
              <Notice tone="danger">{error}</Notice>
            </View>
          ) : null}

          <Card layout={{ gap: 14, marginBottom: space.lg }} tone="tint">
            {hideCalories ? (
              <View layout={{ gap: 4 }}>
                <Text fontSize={11} fontWeight="bold" color={colors.brandStrong}>
                  TODAY, NUTRITION HIDDEN
                </Text>
                <Text fontSize={30} fontWeight="bold" color={colors.ink}>
                  A quiet day
                </Text>
                <Text fontSize={13} color={colors.inkSoft} lineHeight={19}>
                  Calorie numbers are hidden in Settings. You can still review your meals and macros.
                </Text>
              </View>
            ) : (
              <View layout={{ gap: 4 }}>
                <Text fontSize={11} fontWeight="bold" color={colors.brandStrong}>
                  TODAY
                </Text>
                <View layout={{ flexDirection: 'row', alignItems: 'flex-end', gap: 8 }}>
                  <Text fontSize={44} fontWeight="bold" color={colors.ink} lineHeight={46}>
                    {String(roundForDisplay(consumed))}
                  </Text>
                  <Text fontSize={14} color={colors.inkSoft} layout={{ paddingBottom: 6 }}>
                    {goalKcal > 0 ? `of ${roundForDisplay(goalKcal)} kcal` : 'kcal logged'}
                  </Text>
                </View>
                {goalKcal > 0 ? (
                  <Text fontSize={13} color={colors.inkSoft}>
                    {remaining >= 0
                      ? `${roundForDisplay(remaining)} kcal left`
                      : `${roundForDisplay(Math.abs(remaining))} kcal over goal`}
                  </Text>
                ) : (
                  <Text fontSize={13} color={colors.inkSoft}>
                    No daily goal set yet. Add one in Settings.
                  </Text>
                )}
                {data?.totals_range?.kcal ? (
                  <Text fontSize={12} color={colors.muted}>
                    Likely range {formatRange(data.totals_range.kcal)}
                  </Text>
                ) : null}
              </View>
            )}

            {!hideCalories ? <ProgressBar progress={progress} /> : null}

            <View layout={{ gap: 10 }}>
              <MacroBar
                label="Protein"
                value={totals?.protein_g ?? 0}
                goal={goalProtein}
                color={colors.brand}
                hidden={hideCalories}
              />
              <MacroBar
                label="Carbs"
                value={totals?.carb_g ?? 0}
                color={colors.accent}
                hidden={hideCalories}
              />
              <MacroBar
                label="Fat"
                value={totals?.fat_g ?? 0}
                color="#8a5a3b"
                hidden={hideCalories}
              />
            </View>

            {totals?.fiber_g || totals?.sodium_mg ? (
              <Text fontSize={11} color={colors.muted}>
                {totals?.fiber_g ? `Fiber ${Math.round(totals.fiber_g)} g` : ''}
                {totals?.fiber_g && totals?.sodium_mg ? ' · ' : ''}
                {totals?.sodium_mg ? `Sodium ${Math.round(totals.sodium_mg)} mg` : ''}
              </Text>
            ) : null}
          </Card>

          <SectionTitle
            right={
              <Pressable onPress={() => setMainTab('capture')} layout={{ padding: 8 }}>
                <Text fontSize={13} fontWeight="bold" color={colors.brand}>
                  Log a meal
                </Text>
              </Pressable>
            }
          >
            Meals
          </SectionTitle>

          {loading && !data ? (
            <Text fontSize={13} color={colors.muted}>
              Loading today…
            </Text>
          ) : meals.length === 0 ? (
            <EmptyState
              icon={<Icon source={leaf} size={30} tint={colors.brand} />}
              title="Log your first meal"
              body="One top-down photo is enough. Add a note or scale reading if you have them; GramLens shows a range, not false precision."
              action={
                <View layout={{ gap: 8 }}>
                  <Button label="Log a meal" onPress={() => setMainTab('capture')} />
                  <Button
                    label={demoBusy ? 'Adding demo…' : 'Try a demo meal'}
                    variant="secondary"
                    compact
                    disabled={demoBusy}
                    onPress={addDemo}
                  />
                </View>
              }
            />
          ) : (
            <View layout={{ gap: 10 }}>
              {meals.map((meal) => (
                <MealCard
                  key={meal.id}
                  meal={meal}
                  hideCalories={hideCalories}
                  onPress={() => navigation.navigate('Review', { mealId: meal.id })}
                />
              ))}
            </View>
          )}

          <Disclaimer />
    </Page>
  )
}
