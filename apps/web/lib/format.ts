import type { OilLevel, Units } from "./types";

const numberFormatter = new Intl.NumberFormat("en-IN");
const decimalFormatter = new Intl.NumberFormat("en-IN", {
  maximumFractionDigits: 1,
  minimumFractionDigits: 0,
});

export const OIL_GRAMS_PER_TSP = 4.6;
export const GRAMS_PER_OUNCE = 28.349523125;

export function clamp(value: number, min: number, max: number): number {
  if (Number.isNaN(value)) return min;
  return Math.min(max, Math.max(min, value));
}

export function roundTo(value: number, step: number): number {
  if (!Number.isFinite(value) || step <= 0) return 0;
  return Math.round(value / step) * step;
}

/** Display-only calorie rounding: nearest 5 kcal. */
export function roundKcal(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.max(0, roundTo(value, 5));
}

export function formatNumber(value: number, maximumFractionDigits = 0): string {
  if (!Number.isFinite(value)) return "0";
  if (maximumFractionDigits <= 0) return numberFormatter.format(Math.round(value));
  return new Intl.NumberFormat("en-IN", {
    maximumFractionDigits,
    minimumFractionDigits: 0,
  }).format(value);
}

export function formatKcal(value: number): string {
  return `${formatNumber(roundKcal(value))} kcal`;
}

/**
 * Formats a calorie interval. Endpoints are rounded to the nearest 5 for
 * display only; if they collapse to the same number we return a single value.
 */
export function formatKcalRange(
  range: [number, number] | null | undefined,
): string {
  if (!range || range.length !== 2) return "";
  const a = roundKcal(Math.min(range[0], range[1]));
  const b = roundKcal(Math.max(range[0], range[1]));
  if (a === b) return `${formatNumber(a)} kcal`;
  return `${formatNumber(a)}–${formatNumber(b)} kcal`;
}

export function formatSignedKcal(value: number): string {
  const rounded = roundKcal(Math.abs(value));
  if (rounded === 0) return "0 kcal";
  return `${value < 0 ? "−" : "+"}${formatNumber(rounded)} kcal`;
}

export function gramsToTsp(grams: number): number {
  if (!Number.isFinite(grams)) return 0;
  return Math.max(0, grams) / OIL_GRAMS_PER_TSP;
}

export function tspToGrams(tsp: number): number {
  if (!Number.isFinite(tsp)) return 0;
  return Math.max(0, tsp) * OIL_GRAMS_PER_TSP;
}

export function formatTsp(grams: number): string {
  const tsp = gramsToTsp(grams);
  return `${decimalFormatter.format(tsp)} tsp`;
}

export function formatGrams(
  grams: number,
  units: Units | string = "metric",
  maxFractionDigits = 0,
): string {
  const safe = Number.isFinite(grams) ? Math.max(0, grams) : 0;
  if (units === "imperial") {
    const ounces = safe / GRAMS_PER_OUNCE;
    return `${decimalFormatter.format(Number(ounces.toFixed(1)))} oz`;
  }
  return `${formatNumber(safe, maxFractionDigits)} g`;
}

/** Oil weights need one decimal; a rounded "4 g" hides meaningful delta. */
export function formatOil(grams: number): string {
  const safe = Number.isFinite(grams) ? Math.max(0, grams) : 0;
  return `${decimalFormatter.format(Number(safe.toFixed(1)))} g · ${formatTsp(safe)}`;
}

export type ConfidenceTone = "high" | "medium" | "low" | "unknown";

export interface ConfidenceInfo {
  label: string;
  tone: ConfidenceTone;
  description: string;
}

/**
 * Copy is intentionally about evidence quality, never about clinical
 * accuracy. Boundaries follow the grounding contract (0.82 / 0.65).
 */
export function confidenceLabel(
  confidence: number | null | undefined,
  options: { unresolved?: boolean } = {},
): ConfidenceInfo {
  if (options.unresolved) {
    return {
      label: "Needs a match",
      tone: "low",
      description: "No trusted food record matched yet. Search to add nutrition.",
    };
  }
  if (confidence == null || !Number.isFinite(confidence)) {
    return {
      label: "Not scored",
      tone: "unknown",
      description: "This item was entered without a model confidence score.",
    };
  }
  if (confidence >= 0.82) {
    return {
      label: "Confident",
      tone: "high",
      description: "The evidence is consistent. It is still an estimate.",
    };
  }
  if (confidence >= 0.65) {
    return {
      label: "Check this",
      tone: "medium",
      description: "Some uncertainty. Review the grams or food match.",
    };
  }
  return {
    label: "Low confidence",
    tone: "low",
    description: "High uncertainty. Weighing or matching the food will help.",
  };
}

export function formatMacro(
  value: number | null | undefined,
  nutrient: "protein" | "carb" | "fat" | "fiber" = "carb",
): string {
  if (value == null || !Number.isFinite(value)) return "0 g";
  const step = nutrient === "protein" ? 0.5 : 1;
  const rounded = Math.max(0, roundTo(value, step));
  return `${formatNumber(rounded, step === 0.5 ? 1 : 0)} g`;
}

export function oilLevelLabel(level: OilLevel | string | null | undefined): string {
  switch (level) {
    case "light":
      return "Home light";
    case "rich":
      return "Restaurant heavy";
    case "standard":
      return "Standard";
    default:
      return "Standard";
  }
}

export function oilLevelHint(level: OilLevel | string | null | undefined): string {
  switch (level) {
    case "light":
      return "Less oil than a typical home version";
    case "rich":
      return "Restaurant-style, extra oil or ghee";
    case "standard":
      return "A typical home-cooked amount";
    default:
      return "A typical home-cooked amount";
  }
}

export function formatTime(
  iso: string | null | undefined,
  timeZone?: string,
): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("en-IN", {
    hour: "numeric",
    minute: "2-digit",
    timeZone,
  }).format(date);
}

/**
 * Parses YYYY-MM-DD as a calendar date (not UTC midnight) so headings do not
 * shift by a day in negative-offset time zones.
 */
export function parseLocalDate(localDate: string): Date {
  const [year, month, day] = localDate.split("-").map(Number);
  if (!year || !month || !day) return new Date(localDate);
  return new Date(year, month - 1, day);
}

export function formatDateHeading(
  localDate: string | null | undefined,
  todayLocalDate?: string,
): string {
  if (!localDate) return "Unknown day";
  const today =
    todayLocalDate ??
    new Intl.DateTimeFormat("en-CA", {
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).format(new Date());

  if (localDate === today) return "Today";

  const parsed = parseLocalDate(localDate);
  if (Number.isNaN(parsed.getTime())) return localDate;

  const todayDate = parseLocalDate(today);
  const diffDays = Math.round(
    (parsed.getTime() - todayDate.getTime()) / 86_400_000,
  );
  if (diffDays === -1) return "Yesterday";

  return new Intl.DateTimeFormat("en-IN", {
    weekday: "short",
    day: "numeric",
    month: "short",
    ...(parsed.getFullYear() !== todayDate.getFullYear()
      ? { year: "numeric" as const }
      : {}),
  }).format(parsed);
}

export function formatLongDate(date: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-IN", {
    weekday: "long",
    day: "numeric",
    month: "long",
  }).format(date);
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

export function todayInTimeZone(timeZone?: string): string {
  return new Intl.DateTimeFormat("en-CA", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    ...(timeZone ? { timeZone } : {}),
  }).format(new Date());
}

export function greeting(date: Date = new Date()): string {
  const hour = date.getHours();
  if (hour < 5) return "Late night";
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export function clientTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "Asia/Kolkata";
  } catch {
    return "Asia/Kolkata";
  }
}
