"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Disclaimer } from "@/components/Disclaimer";
import { CameraIcon, PlateIcon, RefreshIcon } from "@/components/Icons";
import { MealCard } from "@/components/MealCard";
import { MealListSkeleton } from "@/components/Skeletons";
import {
  ApiError,
  friendlyApiError,
  getMeals,
  getProfile,
  repeatMeal,
} from "@/lib/api";
import { clientTimeZone, formatDateHeading, todayInTimeZone } from "@/lib/format";
import { MEAL_CATEGORIES } from "@/lib/meal";
import type { MealCategory, MealSummary, Profile } from "@/lib/types";
import { useHideCalories } from "@/lib/useLocalFlag";
import styles from "./meals.module.css";

type CategoryFilter = MealCategory | "all";

export default function MealsPage() {
  const router = useRouter();
  const [meals, setMeals] = useState<MealSummary[]>([]);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [categoryFilter, setCategoryFilter] = useState<CategoryFilter>("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadMoreError, setLoadMoreError] = useState("");
  const [repeatingId, setRepeatingId] = useState("");
  const [repeatError, setRepeatError] = useState("");

  useEffect(() => {
    let cancelled = false;

    Promise.allSettled([
      getMeals(50, 0, categoryFilter === "all" ? undefined : categoryFilter),
      getProfile(),
    ])
      .then(([mealsResult, profileResult]) => {
        if (cancelled) return;
        if (profileResult.status === "fulfilled") setProfile(profileResult.value);
        if (mealsResult.status === "fulfilled") {
          setMeals(mealsResult.value.meals);
          setHasMore(mealsResult.value.has_more === true);
        } else {
          const reason = mealsResult.reason;
          if (reason instanceof ApiError && reason.status === 401) return;
          setMeals([]);
          setError(friendlyApiError(reason, "Couldn't load your meal history."));
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [attempt, categoryFilter]);

  const hideCalories = useHideCalories(Boolean(profile), profile?.hide_calories);
  const today = todayInTimeZone(clientTimeZone());

  const chooseFilter = (value: CategoryFilter) => {
    if (value === categoryFilter) return;
    setError("");
    setLoading(true);
    setCategoryFilter(value);
  };

  const usuals = useMemo(() => {
    const counts = new Map<string, { meal: MealSummary; count: number }>();
    for (const meal of meals) {
      if (meal.status !== "saved" || !meal.title?.trim()) continue;
      const key = meal.title.trim().toLowerCase();
      const existing = counts.get(key);
      if (existing) existing.count += 1;
      else counts.set(key, { meal, count: 1 });
    }
    return [...counts.values()]
      .filter((entry) => entry.count >= 2)
      .sort((a, b) => b.count - a.count)
      .slice(0, 3);
  }, [meals]);

  const logAgain = async (meal: MealSummary) => {
    if (repeatingId) return;
    setRepeatingId(meal.id);
    setRepeatError("");
    try {
      const copy = await repeatMeal(meal.id);
      router.push(`/meals/${copy.id}`);
    } catch (repeatFailure) {
      setRepeatError(
        friendlyApiError(repeatFailure, "Couldn't log that meal again."),
      );
    } finally {
      setRepeatingId("");
    }
  };

  const loadMore = async () => {
    if (loadingMore || !hasMore) return;
    setLoadingMore(true);
    setLoadMoreError("");
    try {
      const next = await getMeals(
        50,
        meals.length,
        categoryFilter === "all" ? undefined : categoryFilter,
      );
      setMeals((current) => {
        const seen = new Set(current.map((meal) => meal.id));
        return [...current, ...next.meals.filter((meal) => !seen.has(meal.id))];
      });
      setHasMore(next.has_more === true);
    } catch (loadFailure) {
      setLoadMoreError(
        friendlyApiError(loadFailure, "Couldn't load older meals."),
      );
    } finally {
      setLoadingMore(false);
    }
  };

  const groups = useMemo(() => {
    const sorted = [...meals].sort((a, b) => {
      const aTime = a.eaten_at ? new Date(a.eaten_at).getTime() : 0;
      const bTime = b.eaten_at ? new Date(b.eaten_at).getTime() : 0;
      return bTime - aTime;
    });
    const map = new Map<string, MealSummary[]>();
    for (const meal of sorted) {
      const key = meal.local_date ?? "Earlier";
      const bucket = map.get(key);
      if (bucket) bucket.push(meal);
      else map.set(key, [meal]);
    }
    return Array.from(map.entries());
  }, [meals]);

  return (
    <div className={`${styles.page} fadeIn`}>
      <header className={styles.header}>
        <div>
          <p className="pageKicker">Your kitchen log</p>
          <h1 className="pageTitle">Meals</h1>
          <p className="pageSubtitle">
            {loading
              ? "Loading…"
              : meals.length === 0
                ? "Saved meals show up here."
                : `${meals.length} recent ${meals.length === 1 ? "meal" : "meals"}`}
          </p>
        </div>
      </header>

      <div
        className="chipRow"
        role="group"
        aria-label="Filter meals by type"
        style={{ marginBottom: 16 }}
      >
        <button
          type="button"
          className="chip"
          aria-pressed={categoryFilter === "all"}
          onClick={() => chooseFilter("all")}
        >
          All
        </button>
        {MEAL_CATEGORIES.map((category) => (
          <button
            key={category.value}
            type="button"
            className="chip"
            aria-pressed={categoryFilter === category.value}
            onClick={() => chooseFilter(category.value)}
          >
            {category.label}
          </button>
        ))}
      </div>

      {loading ? (
        <MealListSkeleton count={4} />
      ) : error ? (
        <div className="errorPanel">
          <h2>History didn&apos;t load</h2>
          <p>{error}</p>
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
        </div>
      ) : groups.length === 0 ? (
        <div className="emptyState">
          <span className="emptyIcon" aria-hidden="true">
            <PlateIcon size={30} />
          </span>
          <h2 className="emptyTitle">
            {categoryFilter === "all" ? "No meals yet" : "No meals here yet"}
          </h2>
          <p className="emptyText">
            {categoryFilter === "all"
              ? "Take a photo of your plate. You can check the items before saving."
              : "Try another meal type, or log one from Capture."}
          </p>
          <Link className="btn btnPrimary" href="/capture">
            <CameraIcon size={18} />
            Log a meal
          </Link>
        </div>
      ) : (
        <div className={styles.groups}>
          {usuals.length > 0 ? (
            <section className={styles.usuals} aria-labelledby="usuals-heading">
              <div className={styles.usualHead}>
                <h2 id="usuals-heading" className={styles.dayTitle}>
                  Your usuals
                </h2>
                <span className="tiny muted">one tap to log again</span>
              </div>
              <div className="chipRow">
                {usuals.map(({ meal, count }) => (
                  <button
                    key={meal.id}
                    type="button"
                    className="chip"
                    onClick={() => void logAgain(meal)}
                    disabled={repeatingId !== ""}
                  >
                    <RefreshIcon size={14} />
                    {meal.title}
                    <span className={styles.usualCount}>{count}×</span>
                  </button>
                ))}
              </div>
              {repeatError ? (
                <p className="errorText" role="alert">
                  {repeatError}
                </p>
              ) : null}
            </section>
          ) : null}
          {groups.map(([date, groupMeals]) => (
            <section key={date} aria-labelledby={`day-${date}`}>
              <div className={styles.dayHead}>
                <h2 id={`day-${date}`} className={styles.dayTitle}>
                  {date === "Earlier"
                    ? "Earlier"
                    : formatDateHeading(date, today)}
                </h2>
                <span className="tiny muted">
                  {groupMeals.length} {groupMeals.length === 1 ? "meal" : "meals"}
                </span>
              </div>
              <div className={styles.list}>
                {groupMeals.map((meal) => (
                  <MealCard key={meal.id} meal={meal} hiddenCalories={hideCalories} />
                ))}
              </div>
            </section>
          ))}
          {loadMoreError ? (
            <p className="errorText" role="alert">
              {loadMoreError}
            </p>
          ) : null}
          {hasMore ? (
            <button
              type="button"
              className="btn btnSecondary btnBlock"
              onClick={() => void loadMore()}
              disabled={loadingMore}
            >
              {loadingMore ? "Loading older meals…" : "Load older meals"}
            </button>
          ) : null}
        </div>
      )}

      <Disclaimer />
    </div>
  );
}
