import type { StackNavigationProp } from 'nitro-ui-navigation'

export type RootStackParamList = {
  Main: undefined
  Processing: { jobId: string; mealId: string }
  Review: { mealId: string }
  Legal: { kind: 'privacy' | 'terms' }
}

export type RootNavigation = StackNavigationProp<RootStackParamList>

declare global {
  namespace ReactNavigation {
    interface RootParamList extends RootStackParamList {}
  }
}
