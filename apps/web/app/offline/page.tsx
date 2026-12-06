import type { Metadata } from "next";
import Link from "next/link";
import { Brand } from "@/components/Brand";
import { WifiOffIcon } from "@/components/Icons";

export const metadata: Metadata = {
  title: "Offline",
};

export default function OfflinePage() {
  return (
    <div className="offlineShell">
      <main id="main" className="offlineCard">
        <Brand href="/" subtitle="Personal nutrition log" />
        <span
          style={{
            display: "grid",
            placeItems: "center",
            width: 64,
            height: 64,
            borderRadius: "50%",
            background: "var(--surface-2)",
            color: "var(--muted)",
            marginTop: 10,
          }}
          aria-hidden="true"
        >
          <WifiOffIcon size={28} />
        </span>
        <h1>You&apos;re offline</h1>
        <p className="muted">
          You&apos;re offline — analysis needs a connection. Saved meals will load when
          you reconnect.
        </p>
        <Link className="btn btnPrimary btnBlock" href="/">
          Try again
        </Link>
        <p className="tiny muted" style={{ maxWidth: "34ch" }}>
          GramLens does not queue photos or sync meals offline. Nothing you captured is
          lost from this tab unless you close it.
        </p>
      </main>
    </div>
  );
}
