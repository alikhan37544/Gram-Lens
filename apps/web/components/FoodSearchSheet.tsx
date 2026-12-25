"use client";

import { useEffect, useState } from "react";
import {
  createWebPersonalFood,
  friendlyApiError,
  getWebLookupStatus,
  lookupWebFood,
  searchFoods,
} from "@/lib/api";
import { formatGrams, formatKcal } from "@/lib/format";
import { sourceLabel } from "@/lib/meal";
import type { FoodSearchItem, WebCandidate, WebLookupStatus } from "@/lib/types";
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
  const [webStatus, setWebStatus] = useState<WebLookupStatus | null>(null);
  const [webCandidates, setWebCandidates] = useState<WebCandidate[]>([]);
  const [webBusy, setWebBusy] = useState(false);
  const [webError, setWebError] = useState("");

  useEffect(() => {
    if (!open) return;
    let cancelled = false;
    getWebLookupStatus()
      .then((status) => {
        if (!cancelled) setWebStatus(status);
      })
      .catch(() => {
        // Web lookup is optional; a failure just hides the affordance.
      });
    return () => {
      cancelled = true;
    };
  }, [open]);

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
    setWebCandidates([]);
    setWebError("");
    if (value.trim().length < 2) {
      setResults([]);
      setLoading(false);
      setSearched(false);
    } else {
      setLoading(true);
    }
  };

  const runWebLookup = async () => {
    const trimmed = query.trim();
    if (trimmed.length < 2 || webBusy) return;
    setWebBusy(true);
    setWebError("");
    try {
      const response = await lookupWebFood(trimmed);
      setWebCandidates(response.candidates);
      if (response.candidates.length === 0) {
        setWebError("No web results were usable. Try a more specific name.");
      }
    } catch (lookupError) {
      setWebError(
        friendlyApiError(lookupError, "Couldn't reach the web lookup service."),
      );
    } finally {
      setWebBusy(false);
    }
  };

  const acceptCandidate = async (candidate: WebCandidate) => {
    if (!candidate.per_100g || webBusy) return;
    setWebBusy(true);
    setWebError("");
    try {
      const created = await createWebPersonalFood({
        name: query.trim(),
        per_100g: candidate.per_100g,
        source_url: candidate.url,
      });
      onSelect({
        id: created.id,
        name: created.name,
        kind: "food",
        source: "personal",
        source_label: "your foods · web value",
        per_100g: created.per_100g,
        confidence: 0.5,
      });
    } catch (acceptError) {
      setWebError(friendlyApiError(acceptError, "Couldn't save that value."));
    } finally {
      setWebBusy(false);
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
            {webStatus?.enabled ? (
              <div className="stack">
                <button
                  type="button"
                  className="btn btnSecondary btnSmall"
                  onClick={() => void runWebLookup()}
                  disabled={webBusy}
                >
                  {webBusy ? "Looking it up…" : "Look this up on the web"}
                </button>
                <p className="helpText">
                  Web results are unverified and may be wrong. Only a value written
                  “per 100 g” can be applied, and you choose it.
                </p>
                {webError ? (
                  <div className="notice noticeDanger" role="alert">
                    <span>{webError}</span>
                  </div>
                ) : null}
                {webCandidates.length > 0 ? (
                  <ul className={styles.list}>
                    {webCandidates.map((candidate) => (
                      <li key={candidate.url}>
                        <div className={styles.result}>
                          <span className={styles.resultMain}>
                            <span className={styles.resultName}>{candidate.title}</span>
                            <span className={styles.resultMeta}>
                              Web source · {candidate.domain}
                            </span>
                            <span className="helpText">{candidate.snippet}</span>
                            <a
                              href={candidate.url}
                              target="_blank"
                              rel="noreferrer noopener"
                              className="helpText"
                            >
                              Open source
                            </a>
                          </span>
                          <span className={styles.resultKcal}>
                            {hiddenCalories ? (
                              "Hidden"
                            ) : candidate.per_100g ? (
                              formatKcal(candidate.per_100g.energy_kcal)
                            ) : (
                              "—"
                            )}
                            {hiddenCalories ? null : (
                              <span className={styles.per}>/100 g</span>
                            )}
                          </span>
                        </div>
                        <button
                          type="button"
                          className="btn btnSecondary btnSmall"
                          onClick={() => void acceptCandidate(candidate)}
                          disabled={webBusy || !candidate.per_100g}
                        >
                          {candidate.per_100g
                            ? "Use this value"
                            : "No per-100 g value to apply"}
                        </button>
                      </li>
                    ))}
                  </ul>
                ) : null}
              </div>
            ) : null}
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
