import Link from "next/link";
import { Brand } from "@/components/Brand";

export default function NotFound() {
  return (
    <div className="offlineShell">
      <main id="main" className="offlineCard">
        <Brand href="/" subtitle="Personal nutrition log" />
        <p className="kicker">404</p>
        <h1>This page isn&apos;t on the menu.</h1>
        <p className="muted">The link may be old, or the meal may have been deleted.</p>
        <Link className="btn btnPrimary btnBlock" href="/">
          Back to Today
        </Link>
        <Link className="btn btnGhost btnSmall" href="/meals">
          Meal history
        </Link>
      </main>
    </div>
  );
}
