/**
 * Browser-side API types for GramLens.
 *
 * Shapes mirror docs/BUILD.md §4 and docs/API.md. Fields are deliberately
 * optional where the API may omit them (older drafts, summaries, partial
 * patches) so the UI degrades honestly instead of inventing values.
 */

export type OilLevel = "light" | "standard" | "rich";
export type ScaleMode = "auto" | "cumulative" | "direct" | "manual" | "none";
export type MealStatus = "review" | "saved" | "processing" | "failed";
export type MealCategory = "breakfast" | "lunch" | "dinner" | "snack";
export type Units = "metric" | "imperial";

export type PhotoRole = "top_down" | "angle_45" | "scale" | "label" | "leftover" | "other";

export type FoodSource =
  | "personal"
  | "gramlens_curated"
  | "usda"
  | "user"
  | "label"
  | "demo"
  | "none";

export interface Per100g {
  energy_kcal: number;
  protein_g: number;
  carb_g: number;
  fat_g: number;
  fiber_g?: number;
  sugar_g?: number;
  sodium_mg?: number;
  sat_fat_g?: number;
  trans_fat_g?: number;
}

export interface MealPhoto {
  id: string;
  role: PhotoRole | string;
  url?: string | null;
  thumbnail_url?: string | null;
}

export interface MealItem {
  id: string;
  temp_id?: string | null;
  name: string;
  brand?: string | null;
  grams: number;
  grams_range?: [number, number] | null;
  helpings?: number | null;
  grams_per_helping?: number | null;
  eaten_fraction: number;
  unit?: string | null;
  per_100g?: Per100g | null;
  kcal: number;
  kcal_range?: [number, number] | null;
  protein_g?: number;
  carb_g?: number;
  fat_g?: number;
  fiber_g?: number;
  sodium_mg?: number;
  source?: FoodSource | string;
  source_id?: string | null;
  source_label?: string | null;
  confidence?: number | null;
  flags?: string[];
  oil_delta_g?: number | null;
  oil_basis?: "included" | "none" | "unknown" | string | null;
  is_user_corrected?: boolean;
  evidence?: string | null;
}

export interface MealTotals {
  kcal: number;
  protein_g: number;
  carb_g: number;
  fat_g: number;
  fiber_g?: number;
  sodium_mg?: number;
}

export interface MealTotalsRange {
  kcal?: [number, number] | null;
  protein_g?: [number, number] | null;
  carb_g?: [number, number] | null;
  fat_g?: [number, number] | null;
  fiber_g?: [number, number] | null;
  sodium_mg?: [number, number] | null;
}

export type Ambiguity =
  | string
  | {
      question?: string;
      message?: string;
      item?: string;
      options?: string[];
      [key: string]: unknown;
    };

export interface MealSummary {
  id: string;
  status: MealStatus | string;
  title?: string | null;
  summary?: string | null;
  meal_category?: MealCategory | string | null;
  eaten_at?: string | null;
  local_date?: string | null;
  note?: string | null;
  thumbnail_url?: string | null;
  photo_url?: string | null;
  totals?: MealTotals | null;
  totals_range?: MealTotalsRange | null;
  kcal?: number | null;
  kcal_range?: [number, number] | null;
  confidence?: number | null;
  item_count?: number | null;
  provider?: string | null;
  fallback_used?: boolean | null;
  photos?: MealPhoto[];
  items?: MealItem[];
}

export interface Meal extends MealSummary {
  status: MealStatus;
  eaten_at: string;
  local_date: string;
  title: string;
  note?: string | null;
  oil_level?: OilLevel | string;
  scale_mode?: ScaleMode | string;
  model?: string | null;
  cost_usd?: number | null;
  latency_ms?: number | null;
  photos: MealPhoto[];
  items: MealItem[];
  totals: MealTotals;
  totals_range: MealTotalsRange;
  warnings?: string[];
  ambiguities?: Ambiguity[];
}

export interface TodayResponse {
  meals: MealSummary[];
  totals: MealTotals;
  totals_range: MealTotalsRange;
}

export interface MealsResponse {
  meals: MealSummary[];
  has_more?: boolean;
}

export interface User {
  id: string;
  email?: string | null;
  timezone?: string | null;
  role?: "owner" | "member" | "viewer" | string;
  status?: "active" | "disabled" | string;
  auth_provider?: "google" | "password" | string;
}

export interface AuthConfig {
  google_enabled: boolean;
  password_enabled: boolean;
  signup_open: boolean;
}

export interface AuthMeResponse {
  user: User;
  csrf_token?: string;
}

export interface LoginResponse {
  user: User;
}

export interface AnalyzeResponse {
  job_id: string;
  meal_id: string;
  status?: string;
}

export interface JobError {
  code?: string;
  message: string;
  retryable?: boolean;
}

export interface Job {
  job_id: string;
  meal_id: string;
  status: "queued" | "processing" | "done" | "failed" | string;
  stage?: "uploaded" | "perceiving" | "grounding" | "calculating" | "done" | string;
  progress?: number;
  provider?: string | null;
  attempt?: number;
  message?: string | null;
  error?: JobError | null;
}

export interface FoodSearchItem {
  id: string;
  name: string;
  kind?: string | null;
  source?: FoodSource | string;
  source_label?: string | null;
  per_100g?: Per100g | null;
  serving_grams?: number | null;
  density_g_ml?: number | null;
  baseline_oil_g_per_100g?: number | null;
  oil_basis?: "included" | "none" | "unknown" | string | null;
  confidence?: number | null;
}

export interface WebCandidate {
  title: string;
  url: string;
  domain: string;
  snippet: string;
  per_100g?: Per100g | null;
}

export interface WebLookupResponse {
  query: string;
  enabled: boolean;
  candidates: WebCandidate[];
  note: string;
}

export interface WebLookupStatus {
  enabled: boolean;
  used_today: number;
  daily_cap: number;
  provider: string;
}

export interface PersonalFoodCreated {
  id: string;
  name: string;
  brand?: string | null;
  source: string;
  per_100g: Per100g;
  use_count?: number;
}

export interface Goals {
  kcal?: number;
  energy_kcal?: number;
  protein_g?: number;
}

export interface Profile {
  id?: string;
  email?: string | null;
  timezone?: string | null;
  goals?: Goals | null;
  goal_kcal?: number | null;
  protein_goal_g?: number | null;
  units?: Units | string | null;
  oil_default?: OilLevel | string | null;
  hide_calories?: boolean | null;
  privacy?: Record<string, unknown> | null;
}

export interface ProfilePatch {
  goals?: { kcal: number; protein_g: number };
  units?: Units;
  oil_default?: OilLevel;
  hide_calories?: boolean;
}

export interface KitchenwareItem {
  id: string;
  label: string;
  type?: string | null;
  shape?: string | null;
  diameter_cm?: number | null;
  height_cm?: number | null;
  volume_ml?: number | null;
  volume_basis?: string | null;
  fill_fraction?: number | null;
  tare_weight_g?: number | null;
  material?: string | null;
  color?: string | null;
  is_default?: boolean;
  source?: string | null;
  confidence?: number | null;
  version?: number | null;
}

export interface MealItemPatch {
  id: string;
  grams?: number;
  helpings?: number;
  eaten_fraction?: number;
  oil_level?: OilLevel;
  food_id?: string;
  name?: string;
  remove?: boolean;
}

export interface MealPatch {
  oil_level?: OilLevel;
  meal_category?: MealCategory;
  note?: string;
  eaten_at?: string;
  status?: "saved";
  items?: MealItemPatch[];
}

export interface DemoResponse {
  id?: string;
  meal_id?: string;
  meal?: Meal;
  status?: string;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    retryable?: boolean;
    request_id?: string;
    provider?: string;
    [key: string]: unknown;
  };
}

