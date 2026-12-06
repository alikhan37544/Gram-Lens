import Link from "next/link";
import styles from "./Brand.module.css";

export function BrandMark({ size = 40 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      role="img"
      aria-label="GramLens"
      className={styles.mark}
    >
      <rect width="64" height="64" rx="17" fill="var(--brand)" />
      <circle cx="31" cy="32" r="17" fill="#fbf7ef" />
      <circle cx="31" cy="32" r="9.5" fill="var(--brand)" opacity="0.92" />
      <path
        d="M31 22.5a9.5 9.5 0 0 1 9.5 9.5"
        fill="none"
        stroke="#d97706"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <circle cx="45.5" cy="18.5" r="5.2" fill="#d97706" />
      <path
        d="M44 20.5 50 26"
        stroke="#fbf7ef"
        strokeWidth="2.4"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function Brand({
  href = "/",
  compact = false,
  subtitle,
}: {
  href?: string;
  compact?: boolean;
  subtitle?: string;
}) {
  return (
    <Link href={href} className={styles.brand} aria-label="GramLens home">
      <BrandMark size={compact ? 34 : 42} />
      <span className={styles.text}>
        <span className={styles.name}>GramLens</span>
        {subtitle ? <span className={styles.subtitle}>{subtitle}</span> : null}
      </span>
    </Link>
  );
}
