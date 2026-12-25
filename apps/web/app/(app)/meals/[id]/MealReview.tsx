"use client";

import {
  useEffect,
  useMemo,
  useState,
  type MouseEvent,
} from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { ConfidenceBadge } from "@/components/ConfidenceBadge";
import { Disclaimer } from "@/components/Disclaimer";
import { FoodSearchSheet } from "@/components/FoodSearchSheet";
import {
  CheckIcon,
  ChevronLeftIcon,
  ClockIcon,
  InfoIcon,
  LeafIcon,
  LockIcon,
  PlusIcon,
  RefreshIcon,
  SearchIcon,
  SpeakerIcon,
  SparklesIcon,
  TrashIcon,
} from "@/components/Icons";
import { MacroBars } from "@/components/MacroBars";
import { Sheet } from "@/components/Sheet";
import { DetailSkeleton } from "@/components/Skeletons";
import {
  ApiError,
  deleteMeal,
  friendlyApiError,
  getMeal,
  getProfile,
  patchMeal,
  repeatMeal,
} from "@/lib/api";
import { FLASH_STORAGE_KEY } from "@/lib/constants";
import { useHideCalories } from "@/lib/useLocalFlag";
import { newId } from "@/lib/ids";
import {
  clamp,
  formatDateHeading,
  formatGrams,
  formatKcal,
  formatKcalRange,
  formatMacro,
  formatNumber,
  formatOil,
  formatTime,
  GRAMS_PER_OUNCE,
  oilLevelLabel,
  roundKcal,
} from "@/lib/format";
import {
  MEAL_CATEGORIES,
  flagLabel,
  isLabelLikeSource,
  mealCategoryFrom,
  mealCategoryLabel,
  oilDeltaGrams,
  oilLevelFrom,
  providerLabel,
  sourceLabel,
} from "@/lib/meal";
import type {
  Ambiguity,
  FoodSearchItem,
  Meal,
  MealCategory,
  MealItemPatch,
  MealTotals,
  OilLevel,
  Per100g,
  Profile,
  Units,
} from "@/lib/types";
import styles from "./review.module.css";

type SheetMode = "swap" | "add" | null;

interface EditableItem {
  key: string;
  serverId: string | null;
  order: number;
  name: string;
  brand: string | null;
  grams: number;
  helpings: number;
  eatenFraction: number;
  per100g: Per100g | null;
  baseKcal: number;
  baseProtein: number;
  baseCarb: number;
  baseFat: number;
  baseKcalRange: [number, number] | null;
  baseEffectiveGrams: number;
  baseOilDeltaG: number;
  baseGrams: number;
  baseHelpings: number;
  baseFraction: number;
  gramsRange: [number, number] | null;
  source: string | null;
  sourceLabelText: string | null;
  confidence: number | null;
  flags: string[];
  evidence: string | null;
  foodId: string | null;
  removed: boolean;
  isNew: boolean;
  isSwapped: boolean;
}

interface ItemPreview {
  kcal: number;
  protein: number;
  carb: number;
  fat: number;
  range: [number, number] | null;
  effective: number;
  oilDelta: number;
}

const OIL_CHOICES: { value: OilLevel; label: string; hint: string }[] = [
  { value: "light", label: "Home light", hint: "Less oil" },
  { value: "standard", label: "Standard", hint: "Usual" },
  { value: "rich", label: "Restaurant heavy", hint: "Rich" },
];

const FRACTIONS = [
  { value: 0.25, label: "¼" },
  { value: 0.5, label: "½" },
  { value: 0.75, label: "¾" },
  { value: 1, label: "All" },
];

const HELPING_CHOICES = [1, 1.5, 2, 3];

function helpingsText(value: number): string {
  const safe = Math.max(0.25, value || 1);
  const number = Number.isInteger(safe) ? String(safe) : String(Number(safe.toFixed(1)));
  return `${number} ${safe <= 1 ? "helping" : "helpings"}`;
}

function summaryFromItems(items: EditableItem[]): string {
  const parts: string[] = [];
  for (const item of items) {
    if (item.removed) continue;
    const name = item.name.trim();
    if (!name) continue;
    parts.push(
      Math.abs(item.helpings - 1) > 0.05
        ? `${helpingsText(item.helpings)} of ${name}`
        : name,
    );
  }
  if (parts.length === 0) return "";
  if (parts.length > 6) {
    return `${parts.slice(0, 5).join(", ")} and ${parts.length - 5} more`;
  }
  if (parts.length === 1) return parts[0];
  if (parts.length === 2) return `${parts[0]} and ${parts[1]}`;
  return `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}`;
}

function toEditableItems(meal: Meal): EditableItem[] {
  return meal.items.map((item, index) => ({
    key: item.id || `item-${index}`,
    serverId: item.id || null,
    order: index,
    name: item.name,
    brand: item.brand ?? null,
    grams: Number.isFinite(item.grams) ? item.grams : 0,
    helpings:
      typeof item.helpings === "number" && item.helpings > 0 ? item.helpings : 1,
    eatenFraction: clamp(item.eaten_fraction ?? 1, 0, 1),
    per100g: item.per_100g ?? null,
    baseKcal: item.kcal ?? 0,
    baseProtein: item.protein_g ?? 0,
    baseCarb: item.carb_g ?? 0,
    baseFat: item.fat_g ?? 0,
    baseKcalRange: item.kcal_range ?? null,
    baseEffectiveGrams:
      Number.isFinite(item.grams) && (item.eaten_fraction ?? 1) > 0
        ? item.grams * (item.eaten_fraction ?? 1)
        : 0,
    baseOilDeltaG: item.oil_delta_g ?? 0,
    baseGrams: item.grams,
    baseHelpings:
      typeof item.helpings === "number" && item.helpings > 0 ? item.helpings : 1,
    baseFraction: item.eaten_fraction ?? 1,
    gramsRange: item.grams_range ?? null,
    source: item.source ?? null,
    sourceLabelText: item.source_label ?? null,
    confidence: item.confidence ?? null,
    flags: item.flags ?? [],
    evidence: item.evidence ?? null,
    foodId: item.source_id ?? null,
    removed: false,
    isNew: false,
    isSwapped: false,
  }));
}

function isEditableUnresolved(item: EditableItem): boolean {
  return (
    item.per100g == null ||
    item.source === "none" ||
    item.flags.includes("unresolved")
  );
}

function previewItem(item: EditableItem): ItemPreview {
  if (item.removed) {
    return {
      kcal: 0,
      protein: 0,
      carb: 0,
      fat: 0,
      range: null,
      effective: 0,
      oilDelta: 0,
    };
  }
  const effective = Math.max(0, item.grams) * clamp(item.eatenFraction, 0, 1);

  if (item.per100g && (item.isNew || item.isSwapped)) {
    const p = item.per100g;
    const factor = effective / 100;
    const ratio =
      item.baseEffectiveGrams > 0 ? effective / item.baseEffectiveGrams : 0;
    const oilDelta = item.baseOilDeltaG * ratio;
    const kcal = Math.max(0, p.energy_kcal * factor + oilDelta * 9);
    return {
      kcal,
      protein: Math.max(0, p.protein_g * factor),
      carb: Math.max(0, p.carb_g * factor),
      fat: Math.max(0, p.fat_g * factor + oilDelta),
      range: [kcal * 0.9, kcal * 1.1],
      effective,
      oilDelta,
    };
  }

  const ratio =
    item.baseEffectiveGrams > 0 ? effective / item.baseEffectiveGrams : 0;
  return {
    kcal: Math.max(0, item.baseKcal * ratio),
    protein: Math.max(0, item.baseProtein * ratio),
    carb: Math.max(0, item.baseCarb * ratio),
    fat: Math.max(0, item.baseFat * ratio),
    range: item.baseKcalRange
      ? [item.baseKcalRange[0] * ratio, item.baseKcalRange[1] * ratio]
      : null,
    effective,
    oilDelta: item.baseOilDeltaG * ratio,
  };
}

function ambiguityText(ambiguity: Ambiguity): string {
  if (typeof ambiguity === "string") return ambiguity;
  const question =
    typeof ambiguity.question === "string" ? ambiguity.question : null;
  const message = typeof ambiguity.message === "string" ? ambiguity.message : null;
  const base = question || message || "Double-check this part of the meal.";
  if (Array.isArray(ambiguity.options) && ambiguity.options.length > 0) {
    return `${base} Options: ${ambiguity.options.join(", ")}.`;
  }
  return base;
}

function sliderBounds(item: EditableItem): { min: number; max: number } {
  const low = item.gramsRange?.[0] ?? item.grams * 0.6;
  const high = item.gramsRange?.[1] ?? item.grams * 1.6;
  const min = Math.max(5, Math.floor(Math.min(low, item.grams) / 5) * 5 - 5);
  let max = Math.min(
    3000,
    Math.max(25, Math.ceil(Math.max(high, item.grams, min + 25) / 5) * 5 + 5),
  );
  if (max <= min) max = min + 25;
  return { min, max };
}

export function MealReview({ mealId }: { mealId: string }) {
  const router = useRouter();
  const [meal, setMeal] = useState<Meal | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [items, setItems] = useState<EditableItem[]>([]);
  const [mealCategory, setMealCategory] = useState<MealCategory>("lunch");
  const [oilLevel, setOilLevel] = useState<OilLevel>("standard");
  const [speaking, setSpeaking] = useState(false);
  const [canSpeak, setCanSpeak] = useState(false);
  const [note, setNote] = useState("");
  const [dirty, setDirty] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [saving, setSaving] = useState(false);
  const [repeating, setRepeating] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [repeatError, setRepeatError] = useState("");
  const [checking, setChecking] = useState(false);
  const [sheetMode, setSheetMode] = useState<SheetMode>(null);
  const [swapKey, setSwapKey] = useState<string | null>(null);
  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState("");

  useEffect(() => {
    let cancelled = false;

    Promise.allSettled([getMeal(mealId), getProfile()])
      .then(([mealResult, profileResult]) => {
        if (cancelled) return;
        if (profileResult.status === "fulfilled") setProfile(profileResult.value);
        if (mealResult.status === "fulfilled") {
          const loaded = mealResult.value;
          setMeal(loaded);
          setItems(toEditableItems(loaded));
          setMealCategory(mealCategoryFrom(loaded.meal_category, loaded.eaten_at));
          setOilLevel(oilLevelFrom(loaded.oil_level));
          setNote(loaded.note ?? "");
          setDirty(false);
        } else {
          const reason = mealResult.reason;
          if (reason instanceof ApiError && reason.status === 401) return;
          if (reason instanceof ApiError && reason.status === 404) {
            setError("This meal isn't here. It may have been deleted.");
          } else {
            setError(friendlyApiError(reason, "Couldn't load this meal."));
          }
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [mealId, attempt]);

  const applyMeal = (next: Meal) => {
    setMeal(next);
    setItems(toEditableItems(next));
    setMealCategory(mealCategoryFrom(next.meal_category, next.eaten_at));
    setOilLevel(oilLevelFrom(next.oil_level));
    setNote(next.note ?? "");
    setDirty(false);
  };

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setCanSpeak(
        "speechSynthesis" in window &&
          typeof SpeechSynthesisUtterance !== "undefined",
      );
    }, 0);
    return () => {
      window.clearTimeout(timer);
      if ("speechSynthesis" in window) window.speechSynthesis.cancel();
    };
  }, []);

  const refreshProcessing = async () => {
    setChecking(true);
    try {
      const next = await getMeal(mealId);
      setError("");
      applyMeal(next);
    } catch (refreshError) {
      if (!(refreshError instanceof ApiError && refreshError.status === 401)) {
        setError(friendlyApiError(refreshError, "Couldn't refresh this analysis."));
      }
    } finally {
      setChecking(false);
    }
  };

  useEffect(() => {
    if (meal?.status !== "processing") return;
    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const next = await getMeal(mealId);
        if (!cancelled && next.status !== "processing") applyMeal(next);
      } catch {
        // A transient poll error; the manual refresh control remains.
      }
    }, 3000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [meal?.status, mealId]);

  useEffect(() => {
    if (!dirty) return;
    const handler = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [dirty]);

  const markDirty = () => setDirty(true);

  const updateItem = (key: string, patch: Partial<EditableItem>) => {
    setItems((current) =>
      current.map((item) => (item.key === key ? { ...item, ...patch } : item)),
    );
    markDirty();
  };

  const setGrams = (item: EditableItem, value: number) => {
    const grams = clamp(Number.isFinite(value) ? value : 1, 1, 5000);
    updateItem(item.key, { grams: Math.round(grams * 10) / 10 });
  };

  const setHelpings = (item: EditableItem, nextHelpings: number) => {
    const current = item.helpings > 0 ? item.helpings : 1;
    const next = clamp(nextHelpings, 0.25, 20);
    const perHelping = item.grams / current;
    updateItem(item.key, {
      helpings: next,
      grams: Math.round(perHelping * next * 10) / 10,
    });
  };

  const toggleRemove = (item: EditableItem) => {
    if (item.isNew) {
      setItems((current) => current.filter((row) => row.key !== item.key));
    } else {
      updateItem(item.key, { removed: !item.removed });
    }
    markDirty();
  };

  const chooseFood = (food: FoodSearchItem) => {
    if (sheetMode === "add") {
      const grams =
        food.serving_grams && food.serving_grams > 0 ? food.serving_grams : 100;
      const per100g = food.per_100g ?? null;
      const factor = per100g ? grams / 100 : 0;
      const newItem: EditableItem = {
        key: newId("item"),
        serverId: null,
        order: 100 + items.length,
        name: food.name,
        brand: null,
        grams,
        helpings: 1,
        eatenFraction: 1,
        per100g,
        baseKcal: per100g ? per100g.energy_kcal * factor : 0,
        baseProtein: per100g ? per100g.protein_g * factor : 0,
        baseCarb: per100g ? per100g.carb_g * factor : 0,
        baseFat: per100g ? per100g.fat_g * factor : 0,
        baseKcalRange: per100g
          ? [
              per100g.energy_kcal * factor * 0.9,
              per100g.energy_kcal * factor * 1.1,
            ]
          : null,
        baseEffectiveGrams: grams,
        baseOilDeltaG: 0,
        baseGrams: grams,
        baseHelpings: 1,
        baseFraction: 1,
        gramsRange: null,
        source: food.source ?? null,
        sourceLabelText: food.source_label ?? null,
        confidence: food.confidence ?? 0.9,
        flags: food.source === "label" ? ["label_used"] : [],
        evidence: "Added by you from food search.",
        foodId: food.id,
            removed: false,
        isNew: true,
        isSwapped: false,
      };
      setItems((current) => [...current, newItem]);
    } else if (sheetMode === "swap" && swapKey) {
      const target = items.find((item) => item.key === swapKey);
      if (!target) return;
      const per100g = food.per_100g ?? target.per100g;
      const effective = target.grams * clamp(target.eatenFraction, 0, 1);
      const factor = per100g ? effective / 100 : 0;
      updateItem(swapKey, {
        name: food.name,
        brand: null,
        per100g,
        baseKcal: per100g ? per100g.energy_kcal * factor : target.baseKcal,
        baseProtein: per100g ? per100g.protein_g * factor : target.baseProtein,
        baseCarb: per100g ? per100g.carb_g * factor : target.baseCarb,
        baseFat: per100g ? per100g.fat_g * factor : target.baseFat,
        baseKcalRange: per100g
          ? [
              per100g.energy_kcal * factor * 0.9,
              per100g.energy_kcal * factor * 1.1,
            ]
          : target.baseKcalRange,
        baseEffectiveGrams: effective,
        source: food.source ?? "personal",
        sourceLabelText: food.source_label ?? null,
        confidence: food.confidence ?? 0.9,
        flags: target.flags.filter((flag) => flag !== "unresolved"),
        evidence: `Matched to ${food.name} by you.`,
        foodId: food.id,
        isSwapped: true,
        removed: false,
      });
    }
    setSheetMode(null);
    setSwapKey(null);
    markDirty();
  };

  const previews = useMemo(() => {
    const map = new Map<string, ItemPreview>();
    for (const item of items) map.set(item.key, previewItem(item));
    return map;
  }, [items]);

  const oilSeparate = useMemo(() => {
    if (!meal) return false;
    const itemKcal = meal.items.reduce((sum, item) => sum + (item.kcal || 0), 0);
    const oilKcal = oilDeltaGrams(meal.items) * 9;
    if (oilKcal <= 0) return false;
    const diff = meal.totals.kcal - itemKcal;
    return Math.abs(diff - oilKcal) <= Math.max(20, oilKcal * 0.4);
  }, [meal]);

  const previewTotals = useMemo<MealTotals>(() => {
    let kcal = 0;
    let protein = 0;
    let carb = 0;
    let fat = 0;
    let oilKcal = 0;
    let oilGrams = 0;

    for (const item of items) {
      const preview = previews.get(item.key);
      if (!preview) continue;
      kcal += preview.kcal;
      protein += preview.protein;
      carb += preview.carb;
      fat += preview.fat;
      oilKcal += preview.oilDelta * 9;
      oilGrams += preview.oilDelta;
    }

    if (oilSeparate) {
      kcal += oilKcal;
      fat += oilGrams;
    }

    return {
      kcal: Math.max(0, kcal),
      protein_g: Math.max(0, protein),
      carb_g: Math.max(0, carb),
      fat_g: Math.max(0, fat),
      fiber_g: meal?.totals.fiber_g ?? 0,
      sodium_mg: meal?.totals.sodium_mg ?? 0,
    };
  }, [items, previews, oilSeparate, meal]);

  const previewRange = useMemo<[number, number] | null>(() => {
    let low = 0;
    let high = 0;
    let hasRange = false;
    let oilKcal = 0;
    for (const item of items) {
      const preview = previews.get(item.key);
      if (!preview || item.removed) continue;
      oilKcal += preview.oilDelta * 9;
      if (preview.range) {
        hasRange = true;
        low += preview.range[0];
        high += preview.range[1];
      }
    }
    if (oilSeparate) {
      low += oilKcal;
      high += oilKcal;
    }
    if (hasRange) return [Math.max(0, low), Math.max(0, high)];
    if (meal?.totals_range?.kcal) {
      if (!dirty || meal.totals.kcal <= 0) return meal.totals_range.kcal;
      const ratio = previewTotals.kcal / meal.totals.kcal;
      return [
        meal.totals_range.kcal[0] * ratio,
        meal.totals_range.kcal[1] * ratio,
      ];
    }
    return null;
  }, [items, previews, oilSeparate, meal, dirty, previewTotals.kcal]);

  const displayTotals = dirty ? previewTotals : (meal?.totals ?? previewTotals);
  const displayRange = dirty ? previewRange : (meal?.totals_range?.kcal ?? previewRange);
  const units: Units = profile?.units === "imperial" ? "imperial" : "metric";
  const hideCalories = useHideCalories(Boolean(profile), profile?.hide_calories);
  const liveSummary = useMemo(() => summaryFromItems(items), [items]);
  const verbalSummary =
    (dirty ? liveSummary : meal?.summary?.trim() || liveSummary) ||
    meal?.title ||
    "Meal";

  const readSummary = () => {
    if (!canSpeak || !meal) return;
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    const pieces = [mealCategoryLabel(mealCategory), verbalSummary].filter(Boolean);
    let text = `${pieces.join(". ")}.`;
    if (!hideCalories) {
      text += ` About ${formatNumber(roundKcal(displayTotals.kcal))} calories`;
      if (displayRange && displayRange[1] > displayRange[0]) {
        text += `, likely ${formatKcalRange(displayRange).replace("kcal", "calories")}`;
      }
      text += ".";
    }
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "en-IN";
    utterance.rate = 0.98;
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    window.speechSynthesis.cancel();
    window.speechSynthesis.speak(utterance);
    setSpeaking(true);
  };

  const originalOilGrams = oilDeltaGrams(meal?.items ?? []);
  const activeItems = items.filter((item) => !item.removed);
  const allLabelItems =
    activeItems.length > 0 &&
    activeItems.every((item) => isLabelLikeSource(item.source));

  const sortedItems = useMemo(() => {
    return [...items].sort((a, b) => {
      if (a.removed !== b.removed) return a.removed ? 1 : -1;
      const aUnresolved = isEditableUnresolved(a);
      const bUnresolved = isEditableUnresolved(b);
      if (aUnresolved !== bUnresolved) return aUnresolved ? -1 : 1;
      const aConf = a.confidence ?? 1;
      const bConf = b.confidence ?? 1;
      if (aConf !== bConf) return aConf - bConf;
      return a.order - b.order;
    });
  }, [items]);

  const unresolvedItems = items.filter(
    (item) => !item.removed && isEditableUnresolved(item),
  );

  const swapTarget = swapKey
    ? items.find((item) => item.key === swapKey) ?? null
    : null;

  const save = async () => {
    if (!meal || saving) return;
    setSaving(true);
    setSaveError("");
    try {
      const itemPatches: MealItemPatch[] = items.flatMap<MealItemPatch>((item) => {
        if (item.removed) {
          return item.serverId ? [{ id: item.serverId, remove: true }] : [];
        }
        if (item.isNew) {
          return [
            {
              id: "new",
              name: item.name,
              grams: Math.max(1, Math.round(item.grams * 10) / 10),
              helpings: item.helpings,
              eaten_fraction: clamp(item.eatenFraction, 0, 1),
              ...(item.foodId ? { food_id: item.foodId } : {}),
            },
          ];
        }
        if (!item.serverId) return [];

        // Send only actual corrections. The API records a correction for every
        // field it receives, so unchanged fields must stay out of the request.
        const patch: MealItemPatch = { id: item.serverId };
        let changed = false;
        const helpingsChanged = Math.abs(item.helpings - item.baseHelpings) > 0.001;
        if (Math.abs(item.grams - item.baseGrams) > 0.05) {
          patch.grams = Math.max(1, Math.round(item.grams * 10) / 10);
          changed = true;
        }
        if (helpingsChanged) {
          patch.helpings = item.helpings;
          changed = true;
          const expected =
            item.baseGrams * (item.helpings / Math.max(item.baseHelpings, 0.25));
          if (Math.abs(item.grams - expected) <= Math.max(0.75, expected * 0.01)) {
            // Let the server scale grams and the original range together.
            delete patch.grams;
          } else if (patch.grams === undefined) {
            // Grams were edited to a non-proportional total (even if they went
            // back to the original value); send the explicit total.
            patch.grams = Math.max(1, Math.round(item.grams * 10) / 10);
          }
        }
        if (Math.abs(item.eatenFraction - item.baseFraction) > 0.0005) {
          patch.eaten_fraction = clamp(item.eatenFraction, 0, 1);
          changed = true;
        }
        if (item.isSwapped && item.foodId) {
          patch.food_id = item.foodId;
          changed = true;
        }
        return changed ? [patch] : [];
      });

      await patchMeal(meal.id, {
        oil_level: oilLevel,
        meal_category: mealCategory,
        note: note.trim(),
        status: "saved",
        items: itemPatches,
      });

      try {
        window.sessionStorage.setItem(FLASH_STORAGE_KEY, "Meal saved.");
      } catch {
        // Storage may be disabled; navigation still works.
      }
      router.push("/");
    } catch (saveFailure) {
      setSaveError(
        friendlyApiError(saveFailure, "Couldn't save this meal. Your edits are still here."),
      );
    } finally {
      setSaving(false);
    }
  };

  const repeat = async () => {
    if (!meal || repeating) return;
    setRepeating(true);
    setRepeatError("");
    try {
      const copy = await repeatMeal(meal.id);
      try {
        window.sessionStorage.setItem(FLASH_STORAGE_KEY, "Logged again.");
      } catch {
        // Storage may be disabled; navigation still works.
      }
      router.push(`/meals/${copy.id}`);
    } catch (repeatFailure) {
      setRepeatError(
        friendlyApiError(repeatFailure, "Couldn't log this meal again."),
      );
    } finally {
      setRepeating(false);
    }
  };

  const confirmDelete = async () => {
    if (!meal || deleting) return;
    setDeleting(true);
    setDeleteError("");
    try {
      await deleteMeal(meal.id);
      setDeleteOpen(false);
      router.push("/meals");
    } catch (deleteFailure) {
      setDeleteError(
        friendlyApiError(deleteFailure, "Couldn't delete this meal."),
      );
    } finally {
      setDeleting(false);
    }
  };

  const backToHistory = (event: MouseEvent<HTMLAnchorElement>) => {
    if (!dirty) return;
    if (!window.confirm("Discard unsaved changes to this meal?")) {
      event.preventDefault();
    }
  };

  if (loading) {
    return (
      <div className={`${styles.page} fadeIn`}>
        <DetailSkeleton />
      </div>
    );
  }

  if (!meal) {
    return (
      <div className={`${styles.page} fadeIn`}>
        <div className="topBar">
          <Link href="/meals" className="backLink">
            <ChevronLeftIcon size={18} />
            Meals
          </Link>
        </div>
        <div className="errorPanel">
          <h2>Meal not available</h2>
          <p>{error || "This meal could not be loaded."}</p>
          <button
            type="button"
            className="btn btnPrimary"
            onClick={() => {
              setLoading(true);
              setError("");
              setAttempt((value) => value + 1);
            }}
          >
            Try again
          </button>
          <Link className="btn btnGhost btnSmall" href="/meals">
            Back to history
          </Link>
        </div>
      </div>
    );
  }

  if (meal.status === "processing") {
    return (
      <div className={`${styles.page} fadeIn`}>
        <div className="topBar">
          <Link href="/meals" className="backLink">
            <ChevronLeftIcon size={18} />
            Meals
          </Link>
        </div>
        <header className={styles.header}>
          <p className="pageKicker">Still analyzing</p>
          <h1 className="pageTitle">{meal.title || "Your meal"}</h1>
          <p className="pageSubtitle">
            The server is still working on this one. This page refreshes every few
            seconds.
          </p>
        </header>
        <section className={`card ${styles.processingCard}`} aria-busy="true">
          <span className={styles.processingIcon} aria-hidden="true">
            <SparklesIcon size={26} />
          </span>
          <h2>Reading photos, matching food, calculating</h2>
          <p className="muted">
            Usually 5–15 seconds. If it stalls, you can go back and retry from your
            draft.
          </p>
          <button
            type="button"
            className="btn btnSecondary btnBlock"
            onClick={() => void refreshProcessing()}
            disabled={checking}
          >
            {checking ? "Checking…" : "Check now"}
          </button>
        </section>
        {error ? (
          <div className="inlineError" role="alert" style={{ marginTop: 14 }}>
            {error}
          </div>
        ) : null}
        <div className="notice" style={{ marginTop: 16 }}>
          <InfoIcon size={18} />
          <span>
            Analysis needs a connection. Nothing is queued offline, and you can leave
            this page safely.
          </span>
        </div>
      </div>
    );
  }

  if (meal.status === "failed") {
    return (
      <div className={`${styles.page} fadeIn`}>
        <div className="topBar">
          <Link href="/meals" className="backLink">
            <ChevronLeftIcon size={18} />
            Meals
          </Link>
        </div>
        <div className="errorPanel">
          <h2>This analysis didn&apos;t finish</h2>
          <p>
            No totals were saved. You can delete this draft and capture the meal again.
          </p>
          <button
            type="button"
            className="btn btnDanger"
            onClick={() => {
              setDeleteError("");
              setDeleteOpen(true);
            }}
          >
            <TrashIcon size={18} />
            Delete failed draft
          </button>
          <Link className="btn btnPrimary" href="/capture">
            Start a new capture
          </Link>
        </div>
        <Sheet
          open={deleteOpen}
          onClose={() => setDeleteOpen(false)}
          title="Delete this draft?"
          description="This removes the failed analysis and its photos."
          footer={
            <>
              <button
                type="button"
                className="btn btnDangerSolid btnBlock"
                onClick={() => void confirmDelete()}
                disabled={deleting}
              >
                {deleting ? "Deleting…" : "Delete draft"}
              </button>
              <button
                type="button"
                className="btn btnSecondary btnBlock"
                onClick={() => setDeleteOpen(false)}
                disabled={deleting}
              >
                Keep it
              </button>
            </>
          }
        >
          <p className="small muted">
            This cannot be undone. Connected evaluation records are scrubbed according
            to the deletion policy.
          </p>
          {deleteError ? (
            <p className="errorText" role="alert">
              {deleteError}
            </p>
          ) : null}
        </Sheet>
      </div>
    );
  }

  const mealTitle = meal.title || "Meal";
  const statusLabel = meal.status === "review" ? "Draft" : "Saved";
  const activeItemCount = items.filter((item) => !item.removed).length;
  const oilGrams = dirty
    ? items.reduce((sum, item) => sum + (previews.get(item.key)?.oilDelta ?? 0), 0)
    : originalOilGrams;

  return (
    <div className={`${styles.page} fadeIn`}>
      <div className="topBar">
        <Link href="/meals" className="backLink" onClick={backToHistory}>
          <ChevronLeftIcon size={18} />
          Meals
        </Link>
        <span className="topBarSpacer" />
        <span className={`badge ${meal.status === "review" ? "badgeAccent" : "badgeBrand"}`}>
          {statusLabel}
        </span>
      </div>

      <header className={styles.header}>
        <p className="pageKicker">{formatDateHeading(meal.local_date)}</p>
        <h1 className="pageTitle">{mealTitle}</h1>
        <div className={styles.metaRow}>
          <span className={styles.meta}>
            <ClockIcon size={14} />
            {formatTime(meal.eaten_at)}
          </span>
          <span className={styles.meta}>
            {activeItemCount} {activeItemCount === 1 ? "item" : "items"}
          </span>
        </div>
        <div
          className={`chipRow ${styles.categoryRow}`}
          role="radiogroup"
          aria-label="Meal category"
        >
          {MEAL_CATEGORIES.map((category) => (
            <button
              key={category.value}
              type="button"
              role="radio"
              aria-checked={mealCategory === category.value}
              className="chip"
              onClick={() => {
                setMealCategory(category.value);
                markDirty();
              }}
            >
              {category.label}
            </button>
          ))}
        </div>
      </header>

      <section className={`card ${styles.summaryCard}`} aria-labelledby="meal-total">
        <div className={styles.summaryHead}>
          <p className={styles.verbalSummary}>{verbalSummary}</p>
          {canSpeak ? (
            <button
              type="button"
              className={styles.listenButton}
              onClick={readSummary}
              aria-pressed={speaking}
              aria-label={speaking ? "Stop reading summary" : "Read summary aloud"}
            >
              <SpeakerIcon size={16} />
              {speaking ? "Stop" : "Listen"}
            </button>
          ) : null}
        </div>
        <div className={styles.summaryTop}>
          <div>
            <p className="kicker">
              {mealCategoryLabel(mealCategory) || "Meal"} · estimated total
            </p>
            <div className={styles.totalLine} id="meal-total">
              {hideCalories ? (
                <>
                  <LockIcon size={22} className={styles.hiddenIcon} />
                  <span className={styles.hiddenTotal}>Nutrition hidden</span>
                </>
              ) : (
                <>
                  <span className={styles.totalNumber}>
                    {formatNumber(roundKcal(displayTotals.kcal))}
                  </span>
                  <span className={styles.totalUnit}>kcal</span>
                </>
              )}
            </div>
            {!hideCalories && displayRange ? (
              <p className={styles.totalRange}>
                Likely {formatKcalRange(displayRange)}
                {dirty ? " · preview" : ""}
              </p>
            ) : null}
            {hideCalories ? (
              <p className={styles.hiddenHint}>
                Calories are hidden in Settings.{" "}
                <Link href="/settings">Change</Link>
              </p>
            ) : null}
          </div>
        </div>

        <div className={styles.macroPanel}>
          <MacroBars totals={displayTotals} />
        </div>
        {!dirty && meal.status === "saved" ? (
          <>
            <p className={styles.savedRow}>
              <CheckIcon size={16} />
              <span>Saved.</span>
            </p>
            <button
              type="button"
              className={`btn btnSecondary btnBlock ${styles.repeatButton}`}
              onClick={() => void repeat()}
              disabled={repeating}
            >
              <RefreshIcon size={17} />
              {repeating ? "Logging…" : "Log this again"}
            </button>
            {repeatError ? (
              <p className="errorText" role="alert">
                {repeatError}
              </p>
            ) : null}
          </>
        ) : null}
      </section>

      <section className={`card ${styles.oilCard}`} aria-labelledby="oil-heading">
        <div className={styles.oilHead}>
          <div>
            <p className="kicker">Cooking</p>
            <h2 id="oil-heading" className={styles.sectionTitle}>
              Oil and richness
            </h2>
          </div>
          <span className="badge badgeBrand">{oilLevelLabel(oilLevel)}</span>
        </div>

        <div className="segmented" role="radiogroup" aria-label="Meal oil level">
          {OIL_CHOICES.map((choice) => (
            <button
              key={choice.value}
              type="button"
              role="radio"
              aria-checked={oilLevel === choice.value}
              className="segment"
              disabled={allLabelItems}
              onClick={() => {
                setOilLevel(choice.value);
                markDirty();
              }}
            >
              {choice.label}
              <small>{choice.hint}</small>
            </button>
          ))}
        </div>

        <div className={styles.oilImpact}>
          <div>
            <span className={styles.oilValue}>
              {formatOil(Math.max(0, oilGrams))}
            </span>
            <span className={styles.oilLabel}>estimated oil delta</span>
          </div>
          <div className={styles.oilKcal}>
            {hideCalories ? "Hidden" : formatKcal(oilGrams * 9)}
            <span className={styles.oilLabel}>from oil</span>
          </div>
        </div>

        <p className="helpText">
          {allLabelItems
            ? "This meal comes from labels, so oil is already counted."
            : "Pick the closest cooking style. Extra oil is added when you save."}
        </p>
        {meal.items.some((item) => isLabelLikeSource(item.source)) && !allLabelItems ? (
          <p className="helpText">Label items keep their own values.</p>
        ) : null}
      </section>

      {unresolvedItems.length > 0 ? (
        <p className={styles.softNote}>
          <InfoIcon size={15} />
          <span>
            {unresolvedItems.length === 1
              ? "One item needs a food match. You can still save it."
              : `${unresolvedItems.length} items need a food match. You can still save them.`}
          </span>
        </p>
      ) : null}
      {(meal.ambiguities ?? []).length > 0 ? (
        <div className={styles.softNotes}>
          {(meal.ambiguities ?? []).map((ambiguity, index) => (
            <p className={styles.softNote} key={`ambiguity-${index}`}>
              <InfoIcon size={15} />
              <span>{ambiguityText(ambiguity)}</span>
            </p>
          ))}
        </div>
      ) : null}

      <section className={styles.itemsSection} aria-labelledby="items-heading">
        <div className="sectionHead">
          <div>
            <h2 id="items-heading" className="sectionTitle">
              Items
            </h2>
            <p className="helpText">Rough guesses are shown first.</p>
          </div>
          <button
            type="button"
            className="btn btnGhost btnSmall"
            onClick={() => {
              setSheetMode("add");
              setSwapKey(null);
            }}
          >
            <PlusIcon size={16} />
            Add
          </button>
        </div>

        {items.length === 0 ? (
          <div className="emptyState">
            <span className="emptyIcon" aria-hidden="true">
              <SearchIcon size={26} />
            </span>
            <h3 className="emptyTitle">No items detected</h3>
            <p className="emptyText">
              Add a missing dish from your foods or the local database. You can still
              save the meal.
            </p>
            <button
              type="button"
              className="btn btnPrimary"
              onClick={() => setSheetMode("add")}
            >
              <PlusIcon size={17} />
              Add missing item
            </button>
          </div>
        ) : (
          <div className={styles.itemList}>
            {sortedItems.map((item) => {
              const preview = previews.get(item.key) ?? previewItem(item);
              const unresolved = isEditableUnresolved(item);
              const bounds = sliderBounds(item);
              const fractionIsPreset = FRACTIONS.some(
                (fraction) => Math.abs(fraction.value - item.eatenFraction) < 0.001,
              );
              const itemRange =
                preview.range && preview.range[1] > preview.range[0]
                  ? formatKcalRange(preview.range)
                  : "";

              return (
                <article
                  key={item.key}
                  className={`card ${styles.itemCard} ${
                    unresolved ? styles.itemUnresolved : ""
                  } ${item.removed ? styles.itemRemoved : ""}`}
                >
                  <div className={styles.itemTop}>
                    <div className={styles.itemTitleWrap}>
                      <h3 className={styles.itemName}>{item.name}</h3>
                      {item.brand ? (
                        <span className="tiny muted">{item.brand}</span>
                      ) : null}
                      <div className={styles.itemBadges}>
                        <ConfidenceBadge
                          confidence={item.confidence}
                          unresolved={unresolved}
                        />
                        <span className="badge badgeNeutral">
                          {sourceLabel(item.source, item.sourceLabelText)}
                        </span>
                        {item.isNew ? (
                          <span className="badge badgeBrand">Added</span>
                        ) : null}
                      </div>
                    </div>
                    <button
                      type="button"
                      className={`iconButton ${styles.removeButton}`}
                      onClick={() => toggleRemove(item)}
                      aria-label={item.removed ? `Undo remove ${item.name}` : `Remove ${item.name}`}
                    >
                      {item.removed ? <LeafIcon size={18} /> : <TrashIcon size={18} />}
                    </button>
                  </div>

                  {item.removed ? (
                    <div className={styles.removedRow}>
                      <span>Removed from this meal.</span>
                      <button
                        type="button"
                        className="btn btnGhost btnSmall"
                        onClick={() => toggleRemove(item)}
                      >
                        Undo
                      </button>
                    </div>
                  ) : (
                    <>
                      {unresolved ? (
                        <p className={styles.unresolvedNote}>
                          No food match yet. Use “Find food” below, or remove this item.
                        </p>
                      ) : (
                        <div className={styles.itemNumbers}>
                          <div className={styles.itemKcal}>
                            {hideCalories ? (
                              <span className={styles.itemKcalHidden}>
                                <LockIcon size={15} />
                                Hidden
                              </span>
                            ) : (
                              <>
                                <strong>{formatKcal(preview.kcal)}</strong>
                                {itemRange ? (
                                  <span className={styles.itemRange}>{itemRange}</span>
                                ) : null}
                              </>
                            )}
                          </div>
                          <div className={styles.itemMacros}>
                            <span>P {formatMacro(preview.protein, "protein")}</span>
                            <span>C {formatMacro(preview.carb, "carb")}</span>
                            <span>F {formatMacro(preview.fat, "fat")}</span>
                          </div>
                        </div>
                      )}

                      {item.evidence ||
                      item.flags.some((flag) => flag !== "unresolved") ? (
                        <details className={styles.whyBlock}>
                          <summary>Why this number?</summary>
                          {item.evidence ? (
                            <p className={styles.evidence}>
                              &ldquo;{item.evidence}&rdquo;
                            </p>
                          ) : null}
                          {item.flags.some((flag) => flag !== "unresolved") ? (
                            <div className={styles.flagRow}>
                              {item.flags
                                .filter((flag) => flag !== "unresolved")
                                .map((flag) => (
                                  <span key={flag} className="badge badgeNeutral">
                                    {flagLabel(flag)}
                                  </span>
                                ))}
                            </div>
                          ) : null}
                        </details>
                      ) : null}

                      <div className={styles.portion}>
                        <div className={styles.portionHead}>
                          <label
                            htmlFor={`grams-${item.key}`}
                            className={styles.portionLabel}
                          >
                            Portion
                          </label>
                          <span className={styles.portionValue}>
                            {formatGrams(preview.effective, units)}
                            {item.eatenFraction < 1
                              ? ` eaten · ${Math.round(item.eatenFraction * 100)}%`
                              : " eaten"}
                          </span>
                        </div>
                        <div className={styles.sliderRow}>
                          <input
                            id={`grams-${item.key}`}
                            type="range"
                            min={bounds.min}
                            max={bounds.max}
                            step={5}
                            value={Math.min(bounds.max, Math.max(bounds.min, item.grams))}
                            onChange={(event) =>
                              setGrams(item, Number(event.target.value))
                            }
                            className={styles.slider}
                            aria-label={`Portion for ${item.name}`}
                          />
                          <div className={styles.gramsBox}>
                            <input
                              type="number"
                              className={styles.gramsInput}
                              value={
                                units === "imperial"
                                  ? Number(
                                      (item.grams / GRAMS_PER_OUNCE).toFixed(1),
                                    )
                                  : Math.round(item.grams)
                              }
                              min={0}
                              max={units === "imperial" ? 176 : 5000}
                              step={units === "imperial" ? 0.1 : 5}
                              onChange={(event) => {
                                const value =
                                  event.target.value === ""
                                    ? 0
                                    : Number(event.target.value);
                                setGrams(
                                  item,
                                  units === "imperial"
                                    ? value * GRAMS_PER_OUNCE
                                    : value,
                                );
                              }}
                              aria-label={`Exact ${
                                units === "imperial" ? "ounces" : "grams"
                              } for ${item.name}`}
                            />
                            <span>{units === "imperial" ? "oz" : "g"}</span>
                          </div>
                        </div>
                        <div className={styles.helpingsRow}>
                          <div>
                            <span className={styles.fractionLabel}>Helpings</span>
                            <span className={styles.helpingsHint}>
                              {" "}
                              · {formatGrams(item.grams / Math.max(item.helpings, 0.25), units)}{" "}
                              each
                            </span>
                          </div>
                          <div className={styles.fractionChips}>
                            {HELPING_CHOICES.map((choice) => (
                              <button
                                key={choice}
                                type="button"
                                className={styles.fractionChip}
                                aria-pressed={
                                  Math.abs(item.helpings - choice) < 0.001
                                }
                                onClick={() => setHelpings(item, choice)}
                                aria-label={`${helpingsText(choice)} of ${item.name}`}
                              >
                                {Number.isInteger(choice) ? choice : choice.toFixed(1)}
                              </button>
                            ))}
                            {!HELPING_CHOICES.some(
                              (choice) => Math.abs(item.helpings - choice) < 0.001,
                            ) ? (
                              <span className={styles.customFraction}>
                                {helpingsText(item.helpings)}
                              </span>
                            ) : null}
                          </div>
                        </div>

                        <p className={styles.rangeHint}>
                          {item.gramsRange
                            ? `Photo estimate ${formatGrams(
                                item.gramsRange[0],
                                units,
                              )}–${formatGrams(item.gramsRange[1], units)}`
                            : "Portion is estimated from the photo."}
                        </p>

                        <div className={styles.fractionRow}>
                          <span className={styles.fractionLabel}>Eaten</span>
                          <div className={styles.fractionChips}>
                            {FRACTIONS.map((fraction) => (
                              <button
                                key={fraction.value}
                                type="button"
                                className={styles.fractionChip}
                                aria-pressed={
                                  Math.abs(item.eatenFraction - fraction.value) <
                                  0.001
                                }
                                onClick={() =>
                                  updateItem(item.key, {
                                    eatenFraction: fraction.value,
                                  })
                                }
                              >
                                {fraction.label}
                              </button>
                            ))}
                            {!fractionIsPreset ? (
                              <span className={styles.customFraction}>
                                {Math.round(item.eatenFraction * 100)}%
                              </span>
                            ) : null}
                          </div>
                        </div>
                      </div>

                      <div className={styles.itemActions}>
                        <button
                          type="button"
                          className="btn btnSecondary btnSmall"
                          onClick={() => {
                            setSwapKey(item.key);
                            setSheetMode("swap");
                          }}
                        >
                          <SearchIcon size={15} />
                          {unresolved ? "Find food" : "Change food"}
                        </button>
                      </div>
                    </>
                  )}
                </article>
              );
            })}
          </div>
        )}

        <button
          type="button"
          className="btn btnSecondary btnBlock"
          onClick={() => {
            setSheetMode("add");
            setSwapKey(null);
          }}
          style={{ marginTop: 12 }}
        >
          <PlusIcon size={17} />
          Add missing item
        </button>
      </section>

      <details className={`card ${styles.noteCard}`}>
        <summary>
          <span>
            <strong>Meal note</strong>
            <span className="tiny muted"> optional</span>
          </span>
          <span className={styles.noteHint}>{note ? "Edit" : "Add"}</span>
        </summary>
        <label className="srOnly" htmlFor="review-note">
          Meal note
        </label>
        <textarea
          id="review-note"
          className="textarea"
          value={note}
          maxLength={500}
          onChange={(event) => {
            setNote(event.target.value);
            markDirty();
          }}
          placeholder="Maa's dal, 1 katori; 2 rotis"
        />
      </details>

      {saveError ? (
        <div className="inlineError" role="alert" style={{ marginTop: 14 }}>
          {saveError}
        </div>
      ) : null}

      <details className={`card ${styles.analysisDetails}`}>
        <summary>About this estimate</summary>
        <p className="small muted">
          {providerLabel(meal.provider)}
          {meal.model ? ` · ${meal.model}` : ""}
          {meal.fallback_used ? " · backup provider" : ""}
        </p>
        <div className={styles.analysisBadges}>
          <ConfidenceBadge confidence={meal.confidence} />
        </div>
        {(meal.warnings ?? []).length > 0 ? (
          <ul className={styles.analysisNotes}>
            {(meal.warnings ?? []).map((warning, index) => (
              <li key={`warning-${index}`}>{warning}</li>
            ))}
          </ul>
        ) : null}
      </details>

      {dirty || meal.status !== "saved" ? (
        <>
          <div className={styles.stickySpacer} aria-hidden="true" />
          <div className={styles.stickyActions}>
            <div className={styles.stickyTotal}>
              <span className="kicker">Total</span>
              <strong>
                {hideCalories ? "Hidden" : formatKcal(displayTotals.kcal)}
              </strong>
            </div>
            <button
              type="button"
              className="btn btnPrimary"
              onClick={() => void save()}
              disabled={saving}
            >
              {saving ? "Saving…" : dirty ? "Save changes" : "Save meal"}
            </button>
          </div>
        </>
      ) : null}

      <div className={styles.dangerZone}>
        <button
          type="button"
          className="btn btnDanger btnBlock"
          onClick={() => {
            setDeleteError("");
            setDeleteOpen(true);
          }}
        >
          <TrashIcon size={17} />
          Delete meal
        </button>
        <p className="helpText">Deletes the meal and its photos.</p>
      </div>

      <Disclaimer />

      {sheetMode !== null ? (
        <FoodSearchSheet
          open
          mode={sheetMode === "swap" ? "swap" : "add"}
          initialQuery={swapTarget?.name ?? ""}
          hiddenCalories={hideCalories}
          onClose={() => {
            setSheetMode(null);
            setSwapKey(null);
          }}
          onSelect={chooseFood}
        />
      ) : null}

      <Sheet
        open={deleteOpen}
        onClose={() => {
          if (!deleting) setDeleteOpen(false);
        }}
        title="Delete this meal?"
        description="This cannot be undone."
        footer={
          <>
            <button
              type="button"
              className="btn btnDangerSolid btnBlock"
              onClick={() => void confirmDelete()}
              disabled={deleting}
            >
              {deleting ? "Deleting…" : "Delete meal"}
            </button>
            <button
              type="button"
              className="btn btnSecondary btnBlock"
              onClick={() => setDeleteOpen(false)}
              disabled={deleting}
            >
              Keep meal
            </button>
          </>
        }
      >
        <p className="small muted">
          The meal, its photos, and its analysis record will be removed. This cannot be
          undone.
        </p>
        {deleteError ? (
          <p className="errorText" role="alert" style={{ marginTop: 10 }}>
            {deleteError}
          </p>
        ) : null}
      </Sheet>
    </div>
  );
}
