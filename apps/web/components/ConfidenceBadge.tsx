import { confidenceLabel, type ConfidenceTone } from "@/lib/format";

const toneClass: Record<ConfidenceTone, string> = {
  high: "badge badgeHigh",
  medium: "badge badgeMedium",
  low: "badge badgeLow",
  unknown: "badge badgeNeutral",
};

export function ConfidenceBadge({
  confidence,
  unresolved = false,
  label,
}: {
  confidence?: number | null;
  unresolved?: boolean;
  label?: string;
}) {
  const info = confidenceLabel(confidence, { unresolved });
  return (
    <span
      className={toneClass[info.tone]}
      title={info.description}
      aria-label={`${label ?? info.label}. ${info.description}`}
    >
      {label ?? info.label}
    </span>
  );
}
