"use client";

import { useEffect, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Brand } from "@/components/Brand";
import { InfoIcon, LockIcon } from "@/components/Icons";
import {
  ApiError,
  friendlyApiError,
  GOOGLE_SIGN_IN_URL,
  getAuthConfig,
  getCsrf,
  getMe,
  login,
} from "@/lib/api";
import type { AuthConfig } from "@/lib/types";
import { DISCLAIMER_SHORT } from "@/lib/constants";
import styles from "./login.module.css";

function safeNextPath(): string {
  if (typeof window === "undefined") return "/";
  const raw = new URLSearchParams(window.location.search).get("next");
  if (!raw) return "/";
  if (!raw.startsWith("/") || raw.startsWith("//") || raw.includes("\\")) return "/";
  if (raw.startsWith("/login")) return "/";
  return raw;
}

export default function LoginPage() {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [csrfState, setCsrfState] = useState<"loading" | "ready" | "error">("loading");
  const [csrfMessage, setCsrfMessage] = useState("");
  const [authConfig, setAuthConfig] = useState<AuthConfig | null>(null);
  const [notice, setNotice] = useState("");

  const bootstrapCsrf = async () => {
    setCsrfState("loading");
    setCsrfMessage("");
    try {
      await getCsrf();
      setCsrfState("ready");
    } catch (fetchError) {
      setCsrfState("error");
      setCsrfMessage(
        friendlyApiError(fetchError, "Couldn't reach the server. Check your connection."),
      );
    }
  };

  useEffect(() => {
    let cancelled = false;

    (async () => {
      try {
        await getCsrf();
        if (!cancelled) setCsrfState("ready");
      } catch (fetchError) {
        if (!cancelled) {
          setCsrfState("error");
          setCsrfMessage(
            friendlyApiError(
              fetchError,
              "Couldn't reach the server. Check your connection.",
            ),
          );
        }
      }
    })();

    getMe({ skipAuthRedirect: true })
      .then(() => {
        if (!cancelled) router.replace(safeNextPath());
      })
      .catch(() => {
        // 401 is the expected logged-out state.
      });

    // Sign-in methods are a server fact, not a client guess. A failure here
    // must not hide the password form, so it stays null/absent.
    getAuthConfig()
      .then((config) => {
        if (!cancelled) setAuthConfig(config);
      })
      .catch(() => {
        // Keep the password form usable if config can't be read.
      });

    const params = new URLSearchParams(window.location.search);
    if (params.get("error") === "google_cancelled") {
      queueMicrotask(() => {
        if (!cancelled) {
          setNotice("Google sign-in was cancelled. Try again when you're ready.");
        }
      });
    }

    return () => {
      cancelled = true;
    };
  }, [router]);

  const onSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!password.trim()) {
      setError("Enter your password.");
      return;
    }
    setError("");
    setSubmitting(true);
    try {
      await login(password);
      router.replace(safeNextPath());
    } catch (loginError) {
      if (loginError instanceof ApiError && loginError.status === 401) {
        setError("That password didn't match. Try again.");
      } else if (loginError instanceof ApiError && loginError.status === 429) {
        setError("Too many attempts. Wait a minute, then try again.");
      } else {
        setError(friendlyApiError(loginError, "Couldn't sign in. Try again."));
      }
      setPassword("");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className={styles.page}>
      <main id="main" className={styles.main}>
        <div className={styles.topRow}>
          <Brand subtitle="Personal nutrition log" />
          <span className={`badge badgeBrand ${styles.privateBadge}`}>
            <LockIcon size={12} />
            Private
          </span>
        </div>

        <section className={styles.hero}>
          <p className="pageKicker">Home-cooked Indian meals</p>
          <h1 className={styles.title}>
            Home-cooked meals,
            <br />
            simply logged.
          </h1>
          <p className={styles.lede}>
            Take a photo of your plate. Adjust the portions, add a scale weight, and
            review before saving.
          </p>
          <div className="waveRule" aria-hidden="true" />
        </section>

        <section className={`card cardPad ${styles.formCard}`} aria-labelledby="login-title">
          <div className={styles.formHead}>
            <div>
              <h2 id="login-title" className={styles.formTitle}>
                Sign in
              </h2>
              <p className={styles.formSub}>
                Google for testers; the owner password still works.
              </p>
            </div>
            <span className={styles.lockBadge} aria-hidden="true">
              <LockIcon size={18} />
            </span>
          </div>

          {notice ? (
            <div className="notice" role="status">
              <InfoIcon size={18} />
              <span>{notice}</span>
            </div>
          ) : null}

          {authConfig?.google_enabled ? (
            <>
              <a className="btn btnPrimary btnBlock" href={GOOGLE_SIGN_IN_URL}>
                Continue with Google
              </a>
              <p className="helpText">
                Only emails the owner has allowed can sign in. Your meals stay yours.
              </p>
            </>
          ) : null}

          {authConfig?.google_enabled && authConfig.password_enabled ? (
            <div className={styles.divider} role="separator">
              <span>or use the owner password</span>
            </div>
          ) : null}

          {authConfig && !authConfig.password_enabled && !authConfig.google_enabled ? (
            <div className="notice noticeDanger" role="alert">
              <InfoIcon size={18} />
              <span>No sign-in method is configured on this server.</span>
            </div>
          ) : null}

          {authConfig?.password_enabled !== false ? (
            <form onSubmit={onSubmit} className={styles.form}>
              <div className="field">
                <label className="fieldLabel" htmlFor="password">
                  Password
                </label>
                <div className={styles.passwordWrap}>
                  <input
                    id="password"
                    className={`input ${styles.passwordInput}`}
                    type={showPassword ? "text" : "password"}
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                    autoComplete="current-password"
                    autoFocus
                    enterKeyHint="go"
                    placeholder="Your app password"
                    aria-describedby="password-help"
                    disabled={submitting || csrfState !== "ready"}
                  />
                  <button
                    type="button"
                    className={styles.reveal}
                    onClick={() => setShowPassword((value) => !value)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
                <p id="password-help" className="helpText">
                  Password and session stay on this server. Provider keys never reach the
                  browser.
                </p>
              </div>

              {error ? (
                <div className="inlineError" role="alert">
                  {error}
                </div>
              ) : null}

              {csrfState === "loading" ? (
                <p className="helpText" role="status">
                  Securing this device…
                </p>
              ) : null}

              {csrfState === "error" ? (
                <div className="notice noticeDanger" role="alert">
                  <InfoIcon size={18} />
                  <span>{csrfMessage}</span>
                  <button
                    type="button"
                    className="btn btnSecondary btnSmall"
                    onClick={() => void bootstrapCsrf()}
                  >
                    Retry
                  </button>
                </div>
              ) : null}

              <button
                type="submit"
                className="btn btnPrimary btnBlock"
                disabled={submitting || csrfState !== "ready" || !password}
              >
                {submitting ? "Signing in…" : "Sign in"}
              </button>
            </form>
          ) : null}

          <p className={styles.noSignup}>
            {authConfig?.signup_open
              ? "Access is limited to invited testers. Ask the owner to add your email."
              : "Access is by invitation only. Ask the owner to add your email."}
          </p>
        </section>

        <section className={styles.guardrails} aria-label="Safety and privacy">
          <div className="notice">
            <InfoIcon size={18} />
            <span>
              <strong>Estimates, not medical advice.</strong> {DISCLAIMER_SHORT}
            </span>
          </div>
          <p className={styles.edCopy}>
            One meal is data, not a verdict. If tracking is stressful, pause it and talk
            to someone you trust.
          </p>
          <nav className={styles.links} aria-label="Legal">
            <Link href="/privacy">Privacy</Link>
            <span aria-hidden="true">·</span>
            <Link href="/terms">Terms</Link>
            <span aria-hidden="true">·</span>
            <Link href="/privacy#medical-disclaimer">Medical disclaimer</Link>
            <span aria-hidden="true">·</span>
            <a href="https://findahelpline.com" target="_blank" rel="noreferrer">
              Find a helpline
            </a>
          </nav>
        </section>
      </main>
    </div>
  );
}
