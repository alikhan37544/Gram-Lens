/**
 * API types for the GramLens Android client.
 *
 * Mirror apps/web/lib/types.ts and docs/BUILD.md §4. Android is a thin client:
 * the API remains the source of truth and fields stay optional where the API
 * may omit them.
 */

export type OilLevel = 'light' | 'standard' | 'rich'
export type ScaleMode = 'auto' | 'cumulative' | 'direct' | 'manual' | 'none'
export type MealStatus = 'review' | 'saved' | 'processing' | 'failed'
export type MealCategory = 'breakfast' | 'lunch' | 'dinner' | 'snack'

export type PhotoRole = 'top_down' | 'angle_45' | 'scale' | 'label' | 'leftover' | 'other'

export interface Per100g {
  energy_kcal: number
  protein_g: number
  carb_g: number
  fat_g: number
  fiber_g?: number
  sugar_g?: number
  sodium_mg?: number
  sat_fat_g?: number
  trans_fat_g?: number
}

export interface MealPhoto {
  id: string
  role: PhotoRole | string
  url?: string | null
  thumbnail_url?: string | null
}

export interface MealItem {
  id: string
  temp_id?: string | null
  name: string
  brand?: string | null
  grams: number
  grams_range?: [number, number] | null
  helpings?: number | null
  grams_per_helping?: number | null
  eaten_fraction: number
  unit?: string | null
  per_100g?: Per100g | null
  kcal: number
  kcal_range?: [number, number] | null
  protein_g?: number
  carb_g?: number
  fat_g?: number
  fiber_g?: number
  sodium_mg?: number
  source?: string
  source_id?: string | null
  source_label?: string | null
  confidence?: number | null
  flags?: string[]
  oil_delta_g?: number | null
  oil_basis?: string | null
  is_user_corrected?: boolean
  evidence?: string | null
}

export interface MealTotals {
  kcal: number
  protein_g: number
  carb_g: number
  fat_g: number
  fiber_g?: number
  sodium_mg?: number
}

export type MealTotalsRange = Record<string, [number, number] | null | undefined>

export interface MealSummary {
  id: string
  status: MealStatus | string
  title?: string | null
  summary?: string | null
  meal_category?: MealCategory | string | null
  eaten_at?: string | null
  local_date?: string | null
  note?: string | null
  thumbnail_url?: string | null
  photo_url?: string | null
  totals?: MealTotals | null
  totals_range?: MealTotalsRange | null
  confidence?: number | null
  item_count?: number | null
  provider?: string | null
  fallback_used?: boolean | null
  photos?: MealPhoto[]
  items?: MealItem[]
}

export interface Meal extends MealSummary {
  status: MealStatus
  eaten_at: string
  local_date: string
  title: string
  note?: string | null
  oil_level?: OilLevel | string
  scale_mode?: ScaleMode | string
  model?: string | null
  cost_usd?: number | null
  latency_ms?: number | null
  photos: MealPhoto[]
  items: MealItem[]
  totals: MealTotals
  totals_range: MealTotalsRange
  warnings?: string[]
  ambiguities?: unknown[]
}

export interface TodayResponse {
  meals: MealSummary[]
  totals: MealTotals
  totals_range: MealTotalsRange
}

export interface User {
  id: string
  email?: string | null
  timezone?: string | null
}

export interface AuthMeResponse {
  user: User
  csrf_token?: string
}

export interface AnalyzeResponse {
  job_id: string
  meal_id: string
  status?: string
}

export interface JobError {
  code?: string
  message: string
  retryable?: boolean
}

export interface Job {
  job_id: string
  meal_id: string
  status: 'queued' | 'processing' | 'done' | 'failed' | string
  stage?: string
  progress?: number
  provider?: string | null
  attempt?: number
  message?: string | null
  error?: JobError | null
}

export interface Goals {
  kcal?: number
  energy_kcal?: number
  protein_g?: number
}

export interface Profile {
  goals?: Goals | null
  units?: string | null
  oil_default?: OilLevel | string | null
  hide_calories?: boolean | null
  privacy?: Record<string, unknown> | null
  updated_at?: string | null
}

export interface ProfilePatch {
  goals?: { kcal: number; protein_g: number }
  units?: 'metric' | 'imperial'
  oil_default?: OilLevel
  hide_calories?: boolean
}

export interface MealItemPatch {
  id: string
  grams?: number
  helpings?: number
  eaten_fraction?: number
  oil_level?: OilLevel
  food_id?: string
  name?: string
  remove?: boolean
}

export interface MealPatch {
  oil_level?: OilLevel
  meal_category?: MealCategory
  note?: string
  eaten_at?: string
  items?: MealItemPatch[]
}

export interface ApiErrorBody {
  error: {
    code: string
    message: string
    retryable?: boolean
    request_id?: string
    [key: string]: unknown
  }
}

export interface AuthConfig {
  google_enabled: boolean
  password_enabled: boolean
  signup_open: boolean
}

export interface DeviceStart {
  device_code: string
  user_code: string
  verification_url: string
  expires_in: number
  interval: number
}

export interface DevicePoll {
  status: 'pending' | 'approved' | 'expired'
  session_token?: string | null
  csrf_token?: string | null
  user?: User | null
}
