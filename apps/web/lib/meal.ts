import type { MealCategory, MealItem, MealSummary, OilLevel } from "./types";

export const MEAL_CATEGORIES: { value: MealCategory; label: string }[] = [
  { value: "breakfast", label: "Breakfast" },
  { value: "lunch", label: "Lunch" },
  { value: "dinner", label: "Dinner" },
  { value: "snack", label: "Snacks" },
];

export function mealCategoryLabel(value: string | null | undefined): string {
  switch (value) {
    case "breakfast":
      return "Breakfast";
    case "lunch":
      return "Lunch";
    case "dinner":
      return "Dinner";
    case "snack":
      return "Snacks";
    default:
      return "";
  }
}

export function mealCategoryWord(value: string | null | undefined): string {
  switch (value) {
    case "breakfast":
      return "breakfast";
    case "lunch":
      return "lunch";
    case "dinner":
      return "dinner";
    case "snack":
      return "snack";
    default:
      return "";
  }
}

/** Same boundaries as the API: 5–11 breakfast, 11–16 lunch, 16–19 snack, then dinner. */
export function inferMealCategory(date: Date = new Date()): MealCategory {
  const hour = date.getHours();
  if (hour >= 5 && hour < 11) return "breakfast";
  if (hour >= 11 && hour < 16) return "lunch";
  if (hour >= 16 && hour < 19) return "snack";
  if (hour >= 19) return "dinner";
  return "snack";
}

export function hasMealCategory(value: unknown): value is MealCategory {
  return (
    value === "breakfast" ||
    value === "lunch" ||
    value === "dinner" ||
    value === "snack"
  );
}

export function mealCategoryFrom(
  value: unknown,
  eatenAt?: string | null,
): MealCategory {
  if (hasMealCategory(value)) return value;
  if (eatenAt) {
    const date = new Date(eatenAt);
    if (!Number.isNaN(date.getTime())) return inferMealCategory(date);
  }
  return "snack";
}


export function mealKcal(meal: MealSummary): number | null {
  const value = meal.totals?.kcal ?? meal.kcal;
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

export function mealKcalRange(meal: MealSummary): [number, number] | null {
  const range = meal.kcal_range ?? meal.totals_range?.kcal;
  return Array.isArray(range) && range.length === 2 ? range : null;
}

function preferThumbnail(url: string | null): string | null {
  if (!url) return null;
  if (url.startsWith("/api/photos/") && !url.includes("thumb=")) {
    return `${url}${url.includes("?") ? "&" : "?"}thumb=1`;
  }
  return url;
}

export function mealThumbnail(meal: MealSummary): string | null {
  if (meal.thumbnail_url) return preferThumbnail(meal.thumbnail_url);
  if (meal.photo_url) return preferThumbnail(meal.photo_url);
  const photos = meal.photos ?? [];
  const top = photos.find((photo) => photo.role === "top_down") ?? photos[0];
  return preferThumbnail(top?.thumbnail_url ?? top?.url ?? null);
}

export function mealItemCount(meal: MealSummary): number | null {
  if (meal.items?.length) return meal.items.length;
  return typeof meal.item_count === "number" ? meal.item_count : null;
}

export function mealTitle(meal: MealSummary): string {
  return meal.title?.trim() || "Meal";
}

export function mealSummaryLine(meal: MealSummary): string {
  return meal.summary?.trim() || meal.title?.trim() || "Meal";
}

export function mealStatusLabel(status: string | null | undefined): string | null {
  switch (status) {
    case "review":
      return "Draft";
    case "processing":
      return "Analyzing";
    case "failed":
      return "Failed";
    default:
      return null;
  }
}

export function oilDeltaGrams(items: MealItem[]): number {
  return items.reduce((sum, item) => {
    const grams = item.oil_delta_g;
    return sum + (typeof grams === "number" && Number.isFinite(grams) ? grams : 0);
  }, 0);
}


export function oilLevelFrom(value: string | null | undefined): OilLevel {
  return value === "light" || value === "rich" ? value : "standard";
}

export function isLabelLikeSource(source: string | null | undefined): boolean {
  return source === "label" || source === "packaged";
}

export function sourceLabel(
  source: string | null | undefined,
  fallback: string | null | undefined = null,
): string {
  if (fallback) return fallback;
  switch (source) {
    case "personal":
      return "Your food";
    case "gramlens_curated":
      return "GramLens curated";
    case "usda":
      return "USDA";
    case "user":
      return "Your correction";
    case "label":
      return "Nutrition label";
    case "demo":
      return "Demo data";
    case "none":
      return "Not matched";
    default:
      return "Local database";
  }
}

export function providerLabel(provider: string | null | undefined): string {
  switch (provider) {
    case "deepinfra":
      return "DeepInfra";
    case "mimo":
      return "MiMo";
    case "opencode_go":
      return "OpenCode Go";
    case "mock":
      return "Mock provider";
    case "demo":
      return "Demo data";
    default:
      return provider ? provider.replace(/_/g, " ") : "No new analysis";
  }
}

export function flagLabel(flag: string): string {
  switch (flag) {
    case "oil_adjusted":
      return "Oil adjusted";
    case "unresolved":
      return "Needs a match";
    case "confirm_match":
      return "Check the match";
    case "approximate_match":
      return "Closest match";
    case "ambiguous_match":
      return "Close call";
    case "energy_mismatch":
      return "Energy differs";
    case "oil_estimate":
      return "Oil estimated";
    case "density_estimated":
      return "Density estimated";
    case "leftover_adjustment":
      return "Leftovers adjusted";
    case "scale_used":
      return "Scale used";
    case "label_used":
      return "Label used";
    case "volume_estimated":
      return "Volume estimated";
    case "portion_conflict":
      return "Portion adjusted";
    default:
      return flag.replace(/_/g, " ");
  }
}
