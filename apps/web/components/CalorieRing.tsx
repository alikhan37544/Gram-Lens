import { formatKcalRange, formatNumber, roundKcal } from "@/lib/format";
import { EyeOffIcon } from "./Icons";
import styles from "./CalorieRing.module.css";

const SIZE = 198;
const STROKE = 13;
const RADIUS = (SIZE - STROKE) / 2;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

export function CalorieRing({
  kcal,
  goal,
  range,
  hidden,
  goalNote,
}: {
  kcal: number;
  goal: number;
  range?: [number, number] | null;
  hidden: boolean;
  goalNote?: string;
}) {
  const safeKcal = Number.isFinite(kcal) ? Math.max(0, kcal) : 0;
  const safeGoal = Number.isFinite(goal) && goal > 0 ? goal : 2000;
  const ratio = Math.min(1, safeKcal / safeGoal);
  const over = safeKcal > safeGoal * 1.02;
  const dash = CIRCUMFERENCE * ratio;
  const rangeText = range ? formatKcalRange(range) : "";

  const label = hidden
    ? "Nutrition hidden. Calories are hidden in Settings."
    : `${formatNumber(roundKcal(safeKcal))} kcal logged of a ${formatNumber(
        roundKcal(safeGoal),
      )} kcal goal${rangeText ? `; typical range ${rangeText}` : ""}.`;

  return (
    <div className={styles.wrap}>
      <div className={styles.ring} role="img" aria-label={label}>
        <svg
          width={SIZE}
          height={SIZE}
          viewBox={`0 0 ${SIZE} ${SIZE}`}
          className={styles.svg}
          aria-hidden="true"
        >
          <circle
            cx={SIZE / 2}
            cy={SIZE / 2}
            r={RADIUS}
            fill="none"
            stroke="var(--surface-3)"
            strokeWidth={STROKE}
          />
          {!hidden ? (
            <circle
              cx={SIZE / 2}
              cy={SIZE / 2}
              r={RADIUS}
              fill="none"
              stroke={over ? "var(--accent)" : "var(--brand)"}
              strokeWidth={STROKE}
              strokeLinecap="round"
              strokeDasharray={`${dash} ${CIRCUMFERENCE - dash}`}
              transform={`rotate(-90 ${SIZE / 2} ${SIZE / 2})`}
              className={styles.progress}
            />
          ) : null}
        </svg>

        <div className={styles.center}>
          {hidden ? (
            <>
              <span className={styles.hiddenIcon} aria-hidden="true">
                <EyeOffIcon size={24} />
              </span>
              <span className={styles.hiddenTitle}>Nutrition hidden</span>
              <span className={styles.hiddenHint}>Calories are off in Settings</span>
            </>
          ) : (
            <>
              <span className={styles.value}>{formatNumber(roundKcal(safeKcal))}</span>
              <span className={styles.unit}>kcal logged</span>
              <span className={styles.goal}>
                of {formatNumber(roundKcal(safeGoal))} goal
              </span>
            </>
          )}
        </div>
      </div>

      {!hidden ? (
        <div className={styles.under}>
          {rangeText ? (
            <p className={styles.range}>
              Typical range <strong>{rangeText}</strong>
            </p>
          ) : null}
          {over ? (
            <p className={styles.over}>Above today&apos;s goal — still just an estimate.</p>
          ) : null}
          {goalNote ? <p className={styles.note}>{goalNote}</p> : null}
        </div>
      ) : (
        <p className={styles.note}>
          Estimates are still saved. You can turn numbers back on in Settings.
        </p>
      )}
    </div>
  );
}
