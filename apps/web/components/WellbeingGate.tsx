"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { LeafIcon, PauseIcon } from "./Icons";
import { Disclaimer } from "./Disclaimer";
import { PAUSED_STORAGE_KEY } from "@/lib/constants";
import {
  setLocalStorageFlag,
  useLocalStorageFlag,
} from "@/lib/useLocalFlag";
import styles from "./WellbeingGate.module.css";

const ALWAYS_AVAILABLE = ["/capture", "/settings"];

export function WellbeingGate({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const paused = useLocalStorageFlag(PAUSED_STORAGE_KEY);
  if (!paused || ALWAYS_AVAILABLE.some((path) => pathname.startsWith(path))) {
    return children;
  }

  return (
    <div className={`${styles.page} fadeIn`}>
      <header className={styles.header}>
        <p className="pageKicker">Wellbeing</p>
        <h1 className="pageTitle">Dashboard paused</h1>
      </header>
      <section className={`card ${styles.card}`}>
        <span className={styles.icon} aria-hidden="true">
          <PauseIcon size={26} />
        </span>
        <p>
          Nothing was deleted. Calories and meals are hidden here until you choose
          to resume. If tracking is stressful, pause it and talk to someone you
          trust.
        </p>
        <button
          type="button"
          className="btn btnPrimary btnBlock"
          onClick={() => setLocalStorageFlag(PAUSED_STORAGE_KEY, false)}
        >
          Resume dashboard
        </button>
        <Link className="btn btnGhost btnBlock" href="/settings">
          Adjust wellbeing settings
        </Link>
      </section>
      <div className="notice">
        <LeafIcon size={18} />
        <span>
          You can still log a meal from the camera tab whenever you want. There is
          no streak to keep.
        </span>
      </div>
      <Disclaimer />
    </div>
  );
}
