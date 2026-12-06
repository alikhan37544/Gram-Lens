"use client";

import { useCallback, useEffect, useSyncExternalStore } from "react";

import { HIDE_CALORIES_STORAGE_KEY } from "./constants";

const STORAGE_EVENT = "gramlens-storage";

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(STORAGE_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(STORAGE_EVENT, onChange);
  };
}

export function useLocalStorageFlag(key: string): boolean {
  const getSnapshot = useCallback(() => {
    try {
      return window.localStorage.getItem(key) === "1";
    } catch {
      return false;
    }
  }, [key]);

  const getServerSnapshot = useCallback(() => false, []);

  return useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);
}

/**
 * Calorie visibility fails closed: while the profile is unknown, keep the
 * last explicit choice; default to hidden if there is no choice yet.
 */
export function useHideCalories(
  profileLoaded: boolean,
  profileValue: boolean | null | undefined,
): boolean {
  const localHidden = useSyncExternalStore(
    subscribe,
    () => {
      try {
        return window.localStorage.getItem(HIDE_CALORIES_STORAGE_KEY) !== "0";
      } catch {
        return true;
      }
    },
    () => true,
  );

  useEffect(() => {
    if (!profileLoaded) return;
    try {
      window.localStorage.setItem(
        HIDE_CALORIES_STORAGE_KEY,
        profileValue === true ? "1" : "0",
      );
    } catch {
      // Storage may be unavailable.
    }
  }, [profileLoaded, profileValue]);

  return profileLoaded ? profileValue === true : localHidden;
}

export function setLocalStorageFlag(key: string, value: boolean): void {
  try {
    if (value) window.localStorage.setItem(key, "1");
    else window.localStorage.removeItem(key);
    window.dispatchEvent(new Event(STORAGE_EVENT));
  } catch {
    // Storage can be unavailable in private browsing; the UI still works.
  }
}

export function readSessionFlash(key: string): string | null {
  try {
    const value = window.sessionStorage.getItem(key);
    if (value) window.sessionStorage.removeItem(key);
    return value;
  } catch {
    return null;
  }
}
