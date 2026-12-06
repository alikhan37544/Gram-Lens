"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { CalorieRing } from "@/components/CalorieRing";
import { Disclaimer } from "@/components/Disclaimer";
import { CameraIcon, LeafIcon, PauseIcon, PlateIcon, SlidersIcon } from "@/components/Icons";
import { MacroBars } from "@/components/MacroBars";
import { MealCard } from "@/components/MealCard";
import { MealListSkeleton } from "@/components/Skeletons";
import {
  ApiError,
  friendlyApiError,
  getMeal,
  getProfile,
  getToday,
} from "@/lib/api";
import {
  DEFAULT_GOAL_KCAL,
  ED_COPY,
  FLASH_STORAGE_KEY,
  PAUSED_STORAGE_KEY,
} from "@/lib/constants";
import {
  clientTimeZone,
  formatLongDate,
  formatMacro,
  greeting,
} from "@/lib/format";
import {
  readSessionFlash,
  setLocalStorageFlag,
  useLocalStorageFlag,
} from "@/lib/useLocalFlag";
import type { MealTotals, Profile, TodayResponse } from "@/lib/types";
import styles from "./today.module.css";

const EMPTY_TOTALS: MealTotals = {
  kcal: 0,
  protein_g: 0,
  carb_g: 0,
  fat_g: 0,
  fiber_g: 0,
  sodium_mg: 0,
};

export default function TodayPage() {
  const [today, setToday] = useState<TodayResponse | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const paused = useLocalStorageFlag(PAUSED_STORAGE_KEY);
  const [flash, setFlash] = useState("");
  const [now, setNow] = useState<Date | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setNow(new Date());
      const message = readSessionFlash(FLASH_STORAGE_KEY);
      if (message) setFlash(message);
    }, 0);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const timeZone = clientTimeZone();

    (async () => {
      try {
        const [todayResult, profileResult] = await Promise.allSettled([
          getToday(timeZone),
          getProfile(),
        ]);
        if (cancelled) return;

        if (profileResult.status === "fulfilled") setProfile(profileResult.value);
        if (todayResult.status === "rejected") {
          const reason = todayResult.reason;
          if (reason instanceof ApiError && reason.status === 401) return;
          setError(friendlyApiError(reason, "Couldn't load today's log."));
          return;
        }

        const base = todayResult.value;
        if (!cancelled) {
          setToday(base);
          setLoading(false);
        }

        // Today's summaries omit per-meal ranges and item counts. Fetch the
        // few full meals in parallel so cards can show the honest range.
        const detailed = await Promise.all(
          base.meals.map(async (summary) => {
            try {
              const full = await getMeal(summary.id);
              return { ...summary, ...full };
            } catch {
              return summary;
            }
          }),
        );
        if (!cancelled) setToday({ ...base, meals: detailed });
      } catch (loadFailure) {
        if (!cancelled) {
          setError(
            friendlyApiError(loadFailure, "Couldn't load today's log."),
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const resume = () => {
    setLocalStorageFlag(PAUSED_STORAGE_KEY, false);
  };

  const hideCalories = profile?.hide_calories === true;
  const goalValue =
    profile?.goals?.kcal ??
    profile?.goals?.energy_kcal ??
    profile?.goal_kcal ??
    DEFAULT_GOAL_KCAL;
  const goal = Number.isFinite(goalValue) && goalValue > 0 ? goalValue : DEFAULT_GOAL_KCAL;
  const hasOwnGoal = Boolean(
    profile?.goals?.kcal ?? profile?.goals?.energy_kcal ?? profile?.goal_kcal,
  );
  const proteinGoal = profile?.goals?.protein_g ?? profile?.protein_goal_g ?? 0;
  const totals = today?.totals ?? EMPTY_TOTALS;
  const rawRange = today?.totals_range?.kcal ?? null;
  const range =
    rawRange && (rawRange[0] > 0 || rawRange[1] > 0) ? rawRange : null;
  const meals = [...(today?.meals ?? [])].sort((a, b) => {
    const aTime = a.eaten_at ? new Date(a.eaten_at).getTime() : 0;
    const bTime = b.eaten_at ? new Date(b.eaten_at).getTime() : 0;
    return bTime - aTime;
  });

  const header = (
    <header className={styles.header}>
      <div>
        <p className="pageKicker">{now ? formatLongDate(now) : "Your kitchen log"}</p>
        <h1 className="pageTitle">{now ? greeting(now) : "Welcome"}</h1>
      </div>
      <Link href="/settings" className={styles.settingsLink} aria-label="Open settings">
        <SlidersIcon size={21} />
      </Link>
    </header>
  );

  if (paused) {
    return (
      <div className={`${styles.page} fadeIn`}>
        {header}
        <section className={`card ${styles.pausedCard}`}>
          <span className={styles.pausedIcon} aria-hidden="true">
            <PauseIcon size={26} />
          </span>
          <h2>Dashboard paused</h2>
          <p>
            Nothing was deleted. Calories and meals are hidden until you choose to
            resume. If tracking is stressful, pause it and talk to someone you trust.
          </p>
          <button type="button" className="btn btnPrimary btnBlock" onClick={resume}>
            Resume dashboard
          </button>
          <Link className="btn btnGhost btnBlock" href="/settings">
            Adjust wellbeing settings
          </Link>
        </section>
        <div className="notice" style={{ marginTop: 16 }}>
          <LeafIcon size={18} />
          <span>
            You can still log a meal from the camera tab whenever you want. There is no
            streak to keep.
          </span>
        </div>
        <Disclaimer />
      </div>
    );
  }

  return (
    <div className={`${styles.page} fadeIn`}>
      {header}

      {flash ? (
        <div className="notice noticeSuccess" role="status" style={{ marginBottom: 16 }}>
          <LeafIcon size={18} />
          <span>{flash}</span>
        </div>
      ) : null}

      {loading ? (
        <>
          <div className={`card ${styles.todayCard}`} aria-busy="true">
            <div className="skeleton skeletonLine" style={{ width: 120 }} />
            <div
              className="skeleton skeletonCircle"
              style={{ width: 198, height: 198, margin: "22px auto" }}
            />
            <div className="skeleton skeletonLine" style={{ width: "100%", height: 80 }} />
          </div>
          <div className="section">
            <MealListSkeleton count={2} />
          </div>
        </>
      ) : error ? (
        <div className="errorPanel">
          <h2>Today didn&apos;t load</h2>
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
          <Link className="btn btnGhost btnSmall" href="/meals">
            Go to meal history
          </Link>
        </div>
      ) : (
        <>
          <section className={`card ${styles.todayCard}`} aria-labelledby="today-summary">
            <div className={styles.cardTop}>
              <div>
                <p className="kicker">Today</p>
                <h2 id="today-summary" className={styles.summaryTitle}>
                  Your plate so far
                </h2>
              </div>
              <span className={`badge ${meals.length ? "badgeBrand" : "badgeNeutral"}`}>
                {meals.length} {meals.length === 1 ? "meal" : "meals"}
              </span>
            </div>

            <CalorieRing
              kcal={totals.kcal}
              goal={goal}
              range={range}
              hidden={hideCalories}
              goalNote={
                hasOwnGoal ? undefined : "Default goal — set your own in Settings."
              }
            />

            <div className={styles.macroPanel}>
              <div className={styles.macroHead}>
                <span className="kicker">Energy mix</span>
                <span className="tiny muted">logged today</span>
              </div>
              <MacroBars totals={totals} />
              {proteinGoal > 0 ? (
                <div className={styles.proteinGoal}>
                  <div className="spread">
                    <span>Protein goal</span>
                    <span>
                      {formatMacro(totals.protein_g, "protein")} of{" "}
                      {formatMacro(proteinGoal, "protein")}
                    </span>
                  </div>
                  <div className={styles.proteinTrack} aria-hidden="true">
                    <span
                      className={styles.proteinFill}
                      style={{
                        width: `${Math.min(
                          100,
                          Math.max(0, (totals.protein_g / proteinGoal) * 100),
                        )}%`,
                      }}
                    />
                  </div>
                </div>
              ) : null}
            </div>
          </section>

          <div className={styles.ctaBlock}>
            <Link className="btn btnPrimary btnBlock" href="/capture">
              <CameraIcon size={20} />
              Log a meal
            </Link>
            <p className={styles.ctaHint}>
              One top-down photo is enough. Add 45°, a scale close-up, or a katori preset
              only when it helps.
            </p>
          </div>

          <section className="section" aria-labelledby="today-meals">
            <div className="sectionHead">
              <h2 id="today-meals" className="sectionTitle">
                Your meals
              </h2>
              <Link className="sectionLink" href="/meals">
                History
              </Link>
            </div>

            {meals.length === 0 ? (
              <div className="emptyState">
                <span className="emptyIcon" aria-hidden="true">
                  <PlateIcon size={30} />
                </span>
                <h3 className="emptyTitle">Nothing logged yet</h3>
                <p className="emptyText">
                  Start with one home-cooked meal. One meal is data, not a verdict — and
                  you can correct anything after reviewing it.
                </p>
                <Link className="btn btnSecondary" href="/capture">
                  <CameraIcon size={18} />
                  Capture a meal
                </Link>
              </div>
            ) : (
              <div className={styles.mealList}>
                {meals.map((meal) => (
                  <MealCard
                    key={meal.id}
                    meal={meal}
                    hiddenCalories={hideCalories}
                  />
                ))}
              </div>
            )}
          </section>

          <section className={`notice ${styles.support}`} aria-label="Wellbeing note">
            <LeafIcon size={18} />
            <div>
              <strong>Tracking should feel like a tool, not a test.</strong>
              <p>{ED_COPY[2]}</p>
              <Link href="/settings" className={styles.supportLink}>
                Pause the dashboard
              </Link>
            </div>
          </section>

          <Disclaimer />
        </>
      )}
    </div>
  );
}
