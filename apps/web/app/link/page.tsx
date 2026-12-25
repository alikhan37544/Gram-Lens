"use client";

import { Suspense, useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Brand } from "@/components/Brand";
import { InfoIcon } from "@/components/Icons";
import { ApiError, approveDevice, friendlyApiError, getMe } from "@/lib/api";

type Gate = "loading" | "anonymous" | "ready" | "error";

function LinkDevice() {
  const params = useSearchParams();
  const initialCode = params.get("code") ?? "";
  const [gate, setGate] = useState<Gate>("loading");
  const [gateMessage, setGateMessage] = useState("");
  const [code, setCode] = useState(initialCode.toUpperCase());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [approved, setApproved] = useState(false);

  useEffect(() => {
    let cancelled = false;
    getMe({ skipAuthRedirect: true })
      .then(() => {
        if (!cancelled) setGate("ready");
      })
      .catch((caught: unknown) => {
        if (cancelled) return;
        if (caught instanceof ApiError && caught.status === 401) {
          setGate("anonymous");
          return;
        }
        setGate("error");
        setGateMessage(
          friendlyApiError(caught, "Couldn't reach the server. Try again in a moment."),
        );
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmed = code.trim();
    if (trimmed.length < 8) {
      setError("Enter the 8 characters shown on the app.");
      return;
    }
    setError("");
    setBusy(true);
    try {
      await approveDevice(trimmed);
      setApproved(true);
    } catch (caught) {
      setError(friendlyApiError(caught, "Couldn't link that device. Check the code and try again."));
    } finally {
      setBusy(false);
    }
  };

  const next = `/link${initialCode ? `?code=${encodeURIComponent(initialCode)}` : ""}`;

  return (
    <div className="appShell" style={{ maxWidth: 560, margin: "0 auto", padding: "24px 18px 48px" }}>
      <Brand subtitle="Link the Android app" />

      <section className="card cardPad" style={{ marginTop: 24 }} aria-labelledby="link-title">
        <h1 id="link-title" style={{ fontSize: 24, marginBottom: 8 }}>
          Link this device
        </h1>
        <p className="helpText" style={{ marginBottom: 18 }}>
          The Android app shows an 8-character code. Enter it here to give that app your
          GramLens session. The code expires in 10 minutes and works once.
        </p>

        {gate === "loading" ? (
          <p className="helpText" role="status">
            Checking your session…
          </p>
        ) : null}

        {gate === "anonymous" ? (
          <div className="stack">
            <div className="notice">
              <InfoIcon size={18} />
              <span>Sign in first, then come back to approve the code.</span>
            </div>
            <Link className="btn btnPrimary btnBlock" href={`/login?next=${encodeURIComponent(next)}`}>
              Sign in to continue
            </Link>
          </div>
        ) : null}

        {gate === "error" ? (
          <div className="notice noticeDanger" role="alert">
            <InfoIcon size={18} />
            <span>{gateMessage}</span>
          </div>
        ) : null}

        {gate === "ready" && approved ? (
          <div className="notice" role="status">
            <InfoIcon size={18} />
            <span>
              Linked. Go back to the GramLens app — it finishes signing in by itself.
            </span>
          </div>
        ) : null}

        {gate === "ready" && !approved ? (
          <form onSubmit={submit} className="stack">
            <div className="field">
              <label className="fieldLabel" htmlFor="device-code">
                Code from the app
              </label>
              <input
                id="device-code"
                className="input"
                value={code}
                onChange={(event) => setCode(event.target.value.toUpperCase())}
                placeholder="ABCD-EFGH"
                autoComplete="one-time-code"
                autoCapitalize="characters"
                maxLength={12}
                autoFocus={!initialCode}
              />
            </div>

            {error ? (
              <div className="inlineError" role="alert">
                {error}
              </div>
            ) : null}

            <button type="submit" className="btn btnPrimary btnBlock" disabled={busy}>
              {busy ? "Linking…" : "Approve this device"}
            </button>
            <p className="helpText">
              Only approve a code you started on your own phone. Anyone with this code
              gets your session for 30 days.
            </p>
          </form>
        ) : null}
      </section>
    </div>
  );
}

export default function LinkPage() {
  return (
    <Suspense fallback={<p className="helpText">Loading…</p>}>
      <LinkDevice />
    </Suspense>
  );
}
