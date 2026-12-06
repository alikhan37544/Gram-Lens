"use client";

import { useEffect, useState, type ReactNode } from "react";
import { ApiError, friendlyApiError, getMe } from "@/lib/api";
import { Brand } from "./Brand";

type GateState = "loading" | "ready" | "error";

export function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<GateState>("loading");
  const [message, setMessage] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;

    getMe()
      .then(() => {
        if (!cancelled) setState("ready");
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        // The API helper navigates to /login on 401; avoid flashing an error.
        if (error instanceof ApiError && error.status === 401) return;
        setState("error");
        setMessage(
          error instanceof ApiError
            ? friendlyApiError(error)
            : "The app couldn't reach the server. Check your connection and try again.",
        );
      });

    return () => {
      cancelled = true;
    };
  }, [attempt]);

  if (state === "ready") return <>{children}</>;

  if (state === "error") {
    return (
      <div className="appShell">
        <main id="main" className="appMain">
          <Brand subtitle="Personal nutrition log" />
          <div className="errorPanel" style={{ marginTop: 32 }}>
            <h2>Can&apos;t reach GramLens</h2>
            <p>{message}</p>
            <button
              type="button"
              className="btn btnPrimary"
              onClick={() => {
                setState("loading");
                setMessage("");
                setAttempt((value) => value + 1);
              }}
            >
              Try again
            </button>
            <a className="btn btnGhost btnSmall" href="/login">
              Go to sign in
            </a>
          </div>
        </main>
      </div>
    );
  }

  return (
    <div className="appShell" aria-busy="true" aria-label="Checking your session">
      <main
        id="main"
        className="appMain"
        style={{ display: "grid", placeItems: "center", minHeight: "80dvh" }}
      >
        <div className="stack" style={{ justifyItems: "center", gap: 20 }}>
          <Brand subtitle="Personal nutrition log" />
          <div
            className="skeleton skeletonCircle"
            style={{ width: 44, height: 44, marginTop: 18 }}
          />
          <p className="small muted">Opening your kitchen log…</p>
        </div>
      </main>
    </div>
  );
}
