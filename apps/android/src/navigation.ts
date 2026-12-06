export type RootStackParamList = {
  Main: undefined
  Processing: { jobId: string; mealId: string }
  Review: { mealId: string }
  Legal: { kind: 'privacy' | 'terms' }
}

declare global {
  namespace ReactNavigation {
    interface RootParamList extends RootStackParamList {}
  }
}
