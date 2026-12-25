import { describe, expect, it } from "vitest";
import {
  inferMealCategory,
  mealCategoryFrom,
  mealCategoryLabel,
  mealSummaryLine,
} from "./meal";

describe("meal categories", () => {
  it("infers the same slots as the API", () => {
    expect(inferMealCategory(new Date(2026, 11, 25, 8, 30))).toBe("breakfast");
    expect(inferMealCategory(new Date(2026, 11, 25, 13, 0))).toBe("lunch");
    expect(inferMealCategory(new Date(2026, 11, 25, 17, 30))).toBe("snack");
    expect(inferMealCategory(new Date(2026, 11, 25, 20, 30))).toBe("dinner");
    expect(inferMealCategory(new Date(2026, 11, 25, 2, 0))).toBe("snack");
  });

  it("prefers an explicit category and falls back to eaten_at", () => {
    expect(mealCategoryFrom("dinner", "2026-12-25T08:30:00+05:30")).toBe("dinner");
    expect(mealCategoryFrom("bogus", "2026-12-25T13:00:00+05:30")).toBe("lunch");
    expect(mealCategoryFrom(null, null)).toBe("snack");
  });

  it("labels categories and summary lines", () => {
    expect(mealCategoryLabel("snack")).toBe("Snacks");
    expect(mealCategoryLabel("lunch")).toBe("Lunch");
    expect(mealSummaryLine({ id: "m", status: "saved", summary: "Dal and rice" })).toBe(
      "Dal and rice",
    );
    expect(mealSummaryLine({ id: "m", status: "saved", title: "Breakfast" })).toBe(
      "Breakfast",
    );
  });
});
