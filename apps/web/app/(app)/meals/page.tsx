"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { Disclaimer } from "@/components/Disclaimer";
import { CameraIcon, PlateIcon } from "@/components/Icons";
import { MealCard } from "@/components/MealCard";
import { MealListSkeleton } from "@/components/Skeletons";
import { ApiError, friendlyApiError, getMeals, getProfile } from "@/lib/api";
import { clientTimeZone, formatDateHeading, todayInTimeZone } from "@/lib/format";
import type { MealSummary, Profile } from "@/lib/types";
import { useHideCalories } from "@/lib/useLocalFlag";
import styles from "./meals.module.css";

export default function MealsPage() {
  const [meals, setMeals] = useState<MealSummary[]>([]);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadMoreError, setLoadMoreError] = useState("");

  useEffect(() => {
    let cancelled = false;

    Promise.allSettled([getMeals(50), getProfile()])
      .then(([mealsResult, profileResult]) => {
        if (cancelled) return;
        if (profileResult.status === "fulfilled") setProfile(profileResult.value);
        if (mealsResult.status === "fulfilled") {
          setMeals(mealsResult.value.meals);
          setHasMore(mealsResult.value.has_more === true);
        } else {
          const reason = mealsResult.reason;
          if (reason instanceof ApiError && reason.status === 401) return;
          setError(friendlyApiError(reason, "Couldn't load your meal history."));
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const hideCalories = useHideCalories(Boolean(profile), profile?.hide_calories);
  const today = todayInTimeZone(clientTimeZone());

  const loadMore = async () => {
    if (loadingMore || !hasMore) return;
    setLoadingMore(true);
    setLoadMoreError("");
    try {
      const next = await getMeals(50, meals.length);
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
              ? "Loading your history…"
              : meals.length === 0
                ? "Every meal you save will be here."
                : `${meals.length} recent ${meals.length === 1 ? "meal" : "meals"} · estimates you can revisit`}
          </p>
        </div>
      </header>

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
          <h2 className="emptyTitle">No meals yet</h2>
          <p className="emptyText">
            Capture your first home-cooked plate. You can review the items, grams, and
            oil before anything is saved.
          </p>
          <Link className="btn btnPrimary" href="/capture">
            <CameraIcon size={18} />
            Log a meal
          </Link>
        </div>
      ) : (
        <div className={styles.groups}>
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
