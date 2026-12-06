"use client";

import { useEffect, useState } from "react";
import { friendlyApiError, searchFoods } from "@/lib/api";
import { formatGrams, formatKcal } from "@/lib/format";
import { sourceLabel } from "@/lib/meal";
import type { FoodSearchItem } from "@/lib/types";
import { SearchIcon } from "./Icons";
import { Sheet } from "./Sheet";
import styles from "./FoodSearchSheet.module.css";

export function FoodSearchSheet({
  open,
  mode,
  initialQuery = "",
  hiddenCalories = false,
  onClose,
  onSelect,
}: {
  open: boolean;
  mode: "swap" | "add";
  initialQuery?: string;
  hiddenCalories?: boolean;
  onClose: () => void;
  onSelect: (food: FoodSearchItem) => void;
}) {
  const [query, setQuery] = useState(initialQuery);
  const [results, setResults] = useState<FoodSearchItem[]>([]);
  const [loading, setLoading] = useState(initialQuery.trim().length >= 2);
  const [error, setError] = useState("");
  const [searched, setSearched] = useState(false);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!open) return;
    const trimmed = query.trim();
    if (trimmed.length < 2) return;

    let cancelled = false;
    const timer = window.setTimeout(async () => {
      setLoading(true);
      setError("");
      try {
        const items = await searchFoods(trimmed);
        if (!cancelled) {
          setResults(items);
          setSearched(true);
        }
      } catch (fetchError) {
        if (!cancelled) {
          setError(friendlyApiError(fetchError, "Food search is unavailable right now."));
          setResults([]);
          setSearched(true);
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 320);

    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query, open, retry]);

  const changeQuery = (value: string) => {
    setQuery(value);
    setError("");
    if (value.trim().length < 2) {
      setResults([]);
      setLoading(false);
      setSearched(false);
    } else {
      setLoading(true);
    }
  };

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title={mode === "swap" ? "Swap food" : "Add missing item"}
      description={
        mode === "swap"
          ? "Pick a better match from your foods and the local database."
          : "Search your foods and the local nutrition database."
      }
    >
      <div className={styles.searchWrap}>
        <SearchIcon size={19} className={styles.searchIcon} />
        <input
          data-autofocus
          type="search"
          className={`input ${styles.search}`}
          placeholder="e.g. dal tadka, roti, curd"
          value={query}
          onChange={(event) => changeQuery(event.target.value)}
          aria-label="Search foods"
          maxLength={120}
          autoComplete="off"
          enterKeyHint="search"
        />
      </div>

      <p className="helpText" style={{ marginTop: 8 }}>
        Values are per 100 g. You&apos;ll adjust the portion after choosing.
      </p>

      <div className={styles.results} aria-live="polite">
        {query.trim().length < 2 ? (
          <div className={styles.hint}>
            <p>Type at least two letters — try a dish or an ingredient.</p>
          </div>
        ) : loading ? (
          <div className="stack" aria-label="Searching">
            {[0, 1, 2].map((index) => (
              <div
                key={index}
                className="skeleton"
                style={{ height: 64, borderRadius: 14 }}
              />
            ))}
          </div>
        ) : error ? (
          <div className="notice noticeDanger">
            <span>{error}</span>
            <button
              type="button"
              className="btn btnSecondary btnSmall"
              onClick={() => {
                setLoading(true);
                setRetry((value) => value + 1);
              }}
            >
              Retry
            </button>
          </div>
        ) : searched && results.length === 0 ? (
          <div className={styles.hint}>
            <p>
              No match for <strong>{query.trim()}</strong>. Try a simpler name, or a
              close dish like “dal” or “roti”.
            </p>
          </div>
        ) : (
          <ul className={styles.list}>
            {results.map((food) => {
              const kcal = food.per_100g?.energy_kcal;
              return (
                <li key={food.id}>
                  <button
                    type="button"
                    className={styles.result}
                    onClick={() => onSelect(food)}
                  >
                    <span className={styles.resultMain}>
                      <span className={styles.resultName}>{food.name}</span>
                      <span className={styles.resultMeta}>
                        {sourceLabel(food.source, food.source_label)}
                        {food.serving_grams
                          ? ` · serving ~${formatGrams(food.serving_grams)}`
                          : ""}
                      </span>
                    </span>
                    <span className={styles.resultKcal}>
                      {hiddenCalories
                        ? "Hidden"
                        : typeof kcal === "number"
                          ? formatKcal(kcal)
                          : "—"}
                      {hiddenCalories ? null : (
                        <span className={styles.per}>/100 g</span>
                      )}
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </Sheet>
  );
}
