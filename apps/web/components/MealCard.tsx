import Link from "next/link";
import {
  formatKcal,
  formatKcalRange,
  formatNumber,
  formatTime,
  roundKcal,
} from "@/lib/format";
import {
  mealCategoryLabel,
  mealItemCount,
  mealKcal,
  mealKcalRange,
  mealStatusLabel,
  mealSummaryLine,
  mealThumbnail,
  mealTitle,
} from "@/lib/meal";
import type { MealSummary } from "@/lib/types";
import { ConfidenceBadge } from "./ConfidenceBadge";
import { EyeOffIcon, PlateIcon } from "./Icons";
import styles from "./MealCard.module.css";

export function MealCard({
  meal,
  hiddenCalories,
}: {
  meal: MealSummary;
  hiddenCalories: boolean;
}) {
  const title = mealTitle(meal);
  const summary = mealSummaryLine(meal);
  const thumbnail = mealThumbnail(meal);
  const kcal = mealKcal(meal);
  const range = mealKcalRange(meal);
  const count = mealItemCount(meal);
  const time = formatTime(meal.eaten_at, undefined);
  const status = mealStatusLabel(meal.status);
  const rangeText = range ? formatKcalRange(range) : "";
  const category = mealCategoryLabel(meal.meal_category);

  const meta = [
    category,
    time,
    count != null ? `${count} ${count === 1 ? "item" : "items"}` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  const ariaTotal = hiddenCalories
    ? "nutrition hidden"
    : kcal != null
      ? formatKcal(kcal)
      : "no total yet";

  return (
    <Link
      href={`/meals/${encodeURIComponent(meal.id)}`}
      className={`card ${styles.card}`}
      aria-label={`Open ${title}, ${ariaTotal}`}
    >
      <div className={styles.thumb}>
        {thumbnail ? (
          <img src={thumbnail} alt="" width={64} height={64} loading="lazy" />
        ) : (
          <span className={styles.thumbPlaceholder} aria-hidden="true">
            <PlateIcon size={26} />
          </span>
        )}
      </div>

      <div className={styles.body}>
        <div className={styles.titleRow}>
          <h3 className={styles.title}>{title}</h3>
          {status ? (
            <span
              className={`badge ${
                meal.status === "failed"
                  ? "badgeLow"
                  : meal.status === "review"
                    ? "badgeAccent"
                    : "badgeNeutral"
              }`}
            >
              {status}
            </span>
          ) : null}
        </div>
        {meta ? <p className={styles.meta}>{meta}</p> : null}
        {summary && summary.toLowerCase() !== title.toLowerCase() ? (
          <p className={styles.summary}>{summary}</p>
        ) : null}
        <div className={styles.badges}>
          {typeof meal.confidence === "number" ? (
            <ConfidenceBadge confidence={meal.confidence} />
          ) : null}
          {!hiddenCalories && rangeText ? (
            <span className={`badge badgeNeutral ${styles.rangeBadge}`}>{rangeText}</span>
          ) : null}
        </div>
      </div>

      <div className={styles.kcal}>
        {hiddenCalories ? (
          <span className={styles.hidden}>
            <EyeOffIcon size={15} />
            Hidden
          </span>
        ) : kcal != null ? (
          <>
            <span className={styles.number}>{formatNumber(roundKcal(kcal))}</span>
            <span className={styles.unit}>kcal</span>
          </>
        ) : (
          <span className={styles.pending}>—</span>
        )}
      </div>
    </Link>
  );
}
