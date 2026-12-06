import { formatKcal, roundKcal } from "@/lib/format";
import { mealKcal, mealTitle } from "@/lib/meal";
import type { MealSummary } from "@/lib/types";
import { RefreshIcon, XIcon } from "./Icons";
import styles from "./RepeatSuggestion.module.css";

export function RepeatSuggestion({
  meal,
  label,
  hiddenCalories,
  busy,
  onLog,
  onDismiss,
}: {
  meal: MealSummary;
  label: string;
  hiddenCalories: boolean;
  busy: boolean;
  onLog: () => void;
  onDismiss: () => void;
}) {
  const kcal = mealKcal(meal);
  return (
    <section className={styles.card} aria-label={`${label}: ${mealTitle(meal)}`}>
      <div className={styles.body}>
        <p className={styles.kicker}>{label}</p>
        <p className={styles.title}>{mealTitle(meal)}</p>
        {!hiddenCalories && kcal != null ? (
          <p className={styles.kcal}>{formatKcal(roundKcal(kcal))}</p>
        ) : null}
      </div>
      <div className={styles.actions}>
        <button
          type="button"
          className={`btn btnSecondary btnSmall ${styles.log}`}
          onClick={onLog}
          disabled={busy}
        >
          <RefreshIcon size={15} />
          {busy ? "Logging…" : "Log it"}
        </button>
        <button
          type="button"
          className={styles.dismiss}
          onClick={onDismiss}
          aria-label="Dismiss this suggestion"
        >
          <XIcon size={15} />
        </button>
      </div>
    </section>
  );
}
