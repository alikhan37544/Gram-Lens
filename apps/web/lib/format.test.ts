import { describe, expect, it } from "vitest";
import {
  confidenceLabel,
  formatDateHeading,
  formatGrams,
  formatKcal,
  formatKcalRange,
  formatMacro,
  formatOil,
  formatSignedKcal,
  formatTsp,
  gramsToTsp,
  oilLevelLabel,
  roundKcal,
  tspToGrams,
} from "./format";

describe("roundKcal", () => {
  it("rounds to the nearest 5 kcal for display", () => {
    expect(roundKcal(522)).toBe(520);
    expect(roundKcal(523)).toBe(525);
    expect(roundKcal(527)).toBe(525);
    expect(roundKcal(0)).toBe(0);
  });

  it("never returns a negative or non-finite value", () => {
    expect(roundKcal(-12)).toBe(0);
    expect(roundKcal(Number.NaN)).toBe(0);
  });
});

describe("formatKcal / formatKcalRange", () => {
  it("formats single values with Indian digit grouping", () => {
    expect(formatKcal(522)).toBe("520 kcal");
    expect(formatKcal(1234)).toBe("1,235 kcal");
  });

  it("formats a rounded interval with an en dash", () => {
    expect(formatKcalRange([473, 588])).toBe("475–590 kcal");
  });

  it("collapses an interval that rounds to one number", () => {
    expect(formatKcalRange([470, 472])).toBe("470 kcal");
  });

  it("sorts reversed endpoints and handles missing ranges", () => {
    expect(formatKcalRange([590, 470])).toBe("470–590 kcal");
    expect(formatKcalRange(null)).toBe("");
    expect(formatKcalRange(undefined)).toBe("");
  });

  it("formats signed deltas without implying a deficit target", () => {
    expect(formatSignedKcal(-45)).toBe("−45 kcal");
    expect(formatSignedKcal(45)).toBe("+45 kcal");
    expect(formatSignedKcal(0)).toBe("0 kcal");
  });
});

describe("grams and teaspoons", () => {
  it("renders metric grams", () => {
    expect(formatGrams(180.4)).toBe("180 g");
    expect(formatGrams(1000)).toBe("1,000 g");
    expect(formatGrams(0)).toBe("0 g");
  });

  it("converts grams to ounces for imperial display", () => {
    expect(formatGrams(100, "imperial")).toBe("3.5 oz");
    expect(formatGrams(28.349523125, "imperial")).toBe("1 oz");
  });

  it("converts oil grams to teaspoons", () => {
    expect(gramsToTsp(4.6)).toBe(1);
    expect(gramsToTsp(9.2)).toBe(2);
    expect(gramsToTsp(-5)).toBe(0);
    expect(tspToGrams(2)).toBeCloseTo(9.2, 5);
    expect(formatTsp(3.68)).toBe("0.8 tsp");
  });

  it("shows oil in grams and teaspoons", () => {
    expect(formatOil(3.6)).toBe("3.6 g · 0.8 tsp");
  });
});

describe("confidenceLabel", () => {
  it("uses evidence-quality language, not clinical accuracy", () => {
    const high = confidenceLabel(0.82);
    expect(high.label).toBe("Confident");
    expect(high.tone).toBe("high");
    expect(high.description).toContain("still an estimate");
  });

  it("marks the review band and low band", () => {
    expect(confidenceLabel(0.65)).toMatchObject({ label: "Check this", tone: "medium" });
    expect(confidenceLabel(0.649)).toMatchObject({ label: "Low confidence", tone: "low" });
  });

  it("handles unknown and unresolved items", () => {
    expect(confidenceLabel(null)).toMatchObject({ label: "Not scored", tone: "unknown" });
    expect(confidenceLabel(0.99, { unresolved: true })).toMatchObject({
      label: "Needs a match",
      tone: "low",
    });
  });
});

describe("macros and labels", () => {
  it("rounds protein to 0.5 g and other macros to 1 g", () => {
    expect(formatMacro(24.4, "protein")).toBe("24.5 g");
    expect(formatMacro(24.6, "carb")).toBe("25 g");
    expect(formatMacro(null)).toBe("0 g");
  });

  it("labels oil levels in household language", () => {
    expect(oilLevelLabel("light")).toBe("Home light");
    expect(oilLevelLabel("rich")).toBe("Restaurant heavy");
    expect(oilLevelLabel(undefined)).toBe("Standard");
  });
});

describe("formatDateHeading", () => {
  it("recognises today and yesterday without timezone drift", () => {
    expect(formatDateHeading("2026-12-06", "2026-12-06")).toBe("Today");
    expect(formatDateHeading("2026-12-05", "2026-12-06")).toBe("Yesterday");
    expect(formatDateHeading("2026-12-03", "2026-12-06")).toContain("3");
  });
});
