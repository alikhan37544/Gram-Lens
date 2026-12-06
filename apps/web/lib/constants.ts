export const APP_NAME = "GramLens";
export const APP_VERSION = "0.1.0";
export const APP_TAGLINE = "The honest Indian kitchen nutrition log";

/** Neutral maintenance-ish fallback when the profile has no goal yet. */
export const DEFAULT_GOAL_KCAL = 2000;
export const DEFAULT_PROTEIN_GOAL_G = 0;

export const PAUSED_STORAGE_KEY = "gramlens.dashboard_paused";
export const UNITS_STORAGE_KEY = "gramlens.units";
export const FLASH_STORAGE_KEY = "gramlens.flash";

export const DISCLAIMER_SHORT =
  "Estimates, not medical advice. Allergen and ingredient flags are best-effort, not an allergy-safety guarantee.";

export const ED_COPY = [
  "One meal is data, not a verdict.",
  "You can review and correct anything.",
  "If tracking is stressful, pause it and talk to someone you trust.",
] as const;

export const CRISIS_NOTE =
  "In India, Tele-MANAS is available on 14416 (toll-free, 24×7). Elsewhere, findahelpline.com lists local services.";
