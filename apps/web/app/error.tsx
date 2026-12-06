"use client";

import Link from "next/link";
import { Brand } from "@/components/Brand";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <div className="offlineShell">
      <main id="main" className="offlineCard">
        <Brand href="/" subtitle="Personal nutrition log" />
        <h1>Something went wrong</h1>
        <p className="muted">
          Your saved meals are safe. Try the page again, or go back to Today.
        </p>
        <button type="button" className="btn btnPrimary btnBlock" onClick={reset}>
          Try again
        </button>
        <Link className="btn btnGhost btnSmall" href="/">
          Back to Today
        </Link>
      </main>
    </div>
  );
}
