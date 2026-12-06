import { formatNumber, roundKcal } from "@/lib/format";
import { EyeOffIcon } from "./Icons";
import styles from "./EnergyBand.module.css";

function clampPercent(value: number, domain: number): number {
  if (!Number.isFinite(value) || domain <= 0) return 0;
  return Math.min(100, Math.max(0, (value / domain) * 100));
}

export function EnergyBand({
  kcal,
  goal,
  range,
  hidden,
  goalNote,
}: {
  kcal: number;
  goal?: number | null;
  range?: [number, number] | null;
  hidden: boolean;
  goalNote?: string;
}) {
  const safeKcal = Number.isFinite(kcal) ? Math.max(0, kcal) : 0;
  const safeGoal =
    goal != null && Number.isFinite(goal) && goal > 0 ? goal : null;
  const safeRange =
    range && range[0] >= 0 && range[1] >= range[0] ? range : null;
  const domain = Math.max(
    100,
    Math.ceil(
      Math.max(
        (safeGoal ?? 0) * 1.5,
        safeKcal * 1.2,
        (safeRange?.[1] ?? 0) * 1.1,
      ) / 100,
    ) * 100,
  );
  const markerLeft = clampPercent(safeKcal, domain);
  const goalLeft = safeGoal != null ? clampPercent(safeGoal, domain) : null;
  const bandLeft = safeRange ? clampPercent(safeRange[0], domain) : 0;
  const bandRight = safeRange ? clampPercent(safeRange[1], domain) : 0;
  const bandWidth = Math.max(1.5, bandRight - bandLeft);
  const rangeText = safeRange
    ? `${formatNumber(Math.round(safeRange[0]))}–${formatNumber(Math.round(safeRange[1]))}`
    : "";
  const state =
    !safeRange || safeGoal == null
      ? ""
      : safeGoal < safeRange[0]
        ? "Your range sits above the reference."
        : safeGoal > safeRange[1]
          ? "Your range sits below the reference."
          : "Your range covers the reference.";

  const label = hidden
    ? "Nutrition hidden. Calories are hidden in Settings."
    : [
        `${formatNumber(roundKcal(safeKcal))} kcal logged today`,
        rangeText ? `typical range ${rangeText}` : null,
        safeGoal != null ? `goal ${formatNumber(roundKcal(safeGoal))}` : null,
        state,
      ]
        .filter(Boolean)
        .join("; ");

  if (hidden) {
    return (
      <div className={styles.hidden} role="img" aria-label={label}>
        <span className={styles.hiddenIcon} aria-hidden="true">
          <EyeOffIcon size={22} />
        </span>
        <div>
          <strong>Nutrition hidden</strong>
          <p>Calories are off in Settings. Your meals are still saved.</p>
        </div>
      </div>
    );
  }

  return (
    <div className={styles.wrap} role="img" aria-label={label}>
      <div className={styles.head}>
        <div className={styles.figures}>
          <span className={styles.value}>{formatNumber(roundKcal(safeKcal))}</span>
          <span className={styles.unit}>kcal today</span>
        </div>
        <div className={styles.meta}>
          {rangeText ? (
            <span>
              Range <strong>{rangeText}</strong>
            </span>
          ) : (
            <span>Range not available</span>
          )}
          {safeGoal != null ? (
            <span>Reference {formatNumber(roundKcal(safeGoal))}</span>
          ) : null}
        </div>
      </div>

      <div className={styles.track} aria-hidden="true">
        {safeRange ? (
          <span
            className={styles.band}
            style={{ left: `${bandLeft}%`, width: `${bandWidth}%` }}
          />
        ) : null}
        {goalLeft != null ? (
          <span className={styles.goal} style={{ left: `${goalLeft}%` }} />
        ) : null}
        <span className={styles.marker} style={{ left: `${markerLeft}%` }} />
      </div>

      {state ? <p className={styles.state}>{state}</p> : null}
      {goalNote ? <p className={styles.note}>{goalNote}</p> : null}
    </div>
  );
}
