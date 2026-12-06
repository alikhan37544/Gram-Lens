import { formatMacro } from "@/lib/format";
import type { MealTotals } from "@/lib/types";
import styles from "./MacroBars.module.css";

export function MacroBars({ totals }: { totals: MealTotals }) {
  const protein = Math.max(0, totals.protein_g || 0);
  const carb = Math.max(0, totals.carb_g || 0);
  const fat = Math.max(0, totals.fat_g || 0);

  const energy = {
    protein: protein * 4,
    carb: carb * 4,
    fat: fat * 9,
  };
  const totalEnergy = energy.protein + energy.carb + energy.fat;

  const rows = [
    {
      key: "protein",
      label: "Protein",
      grams: protein,
      pct: totalEnergy ? Math.round((energy.protein / totalEnergy) * 100) : 0,
      className: styles.protein,
    },
    {
      key: "carb",
      label: "Carbs",
      grams: carb,
      pct: totalEnergy ? Math.round((energy.carb / totalEnergy) * 100) : 0,
      className: styles.carb,
    },
    {
      key: "fat",
      label: "Fat",
      grams: fat,
      pct: totalEnergy ? Math.round((energy.fat / totalEnergy) * 100) : 0,
      className: styles.fat,
    },
  ];

  return (
    <div className={styles.wrap}>
      {rows.map((row) => (
        <div key={row.key} className={styles.row}>
          <div className={styles.top}>
            <span className={styles.label}>
              <span className={`${styles.dot} ${row.className}`} aria-hidden="true" />
              {row.label}
            </span>
            <span className={styles.value}>
              {formatMacro(row.grams, row.key as "protein" | "carb" | "fat")}
            </span>
          </div>
          <div
            className={styles.track}
            role="img"
            aria-label={`${row.label}: ${formatMacro(
              row.grams,
              row.key as "protein" | "carb" | "fat",
            )}, ${row.pct}% of logged energy`}
          >
            <span
              className={`${styles.fill} ${row.className}`}
              style={{ width: `${row.pct}%` }}
            />
          </div>
        </div>
      ))}
      <p className={styles.footnote}>
        {totalEnergy > 0
          ? "Share of logged energy, not a target."
          : "Macros appear here after you log a meal."}
      </p>
    </div>
  );
}
