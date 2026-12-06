import type { MealItem, MealSummary, OilLevel } from "./types";

export function isUnresolvedItem(item: MealItem): boolean {
  return (
    item.per_100g == null ||
    (item.flags ?? []).includes("unresolved") ||
    item.source === "none"
  );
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

export function effectiveGrams(item: MealItem, grams?: number, fraction?: number): number {
  const g = grams ?? item.grams;
  const f = fraction ?? item.eaten_fraction ?? 1;
  return Math.max(0, g) * Math.max(0, Math.min(1, f));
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
      return provider ? provider.replace(/_/g, " ") : "Provider not recorded";
  }
}

export function flagLabel(flag: string): string {
  switch (flag) {
    case "oil_adjusted":
      return "Oil adjusted";
    case "unresolved":
      return "Needs a match";
    case "confirm_match":
      return "Confirm match";
    case "energy_mismatch":
      return "Energy mismatch";
    case "scale_used":
      return "Scale used";
    case "label_used":
      return "Label used";
    case "volume_estimated":
      return "Volume estimated";
    default:
      return flag.replace(/_/g, " ");
  }
}
