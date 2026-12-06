import Link from "next/link";

export function Disclaimer({ showLinks = true }: { showLinks?: boolean }) {
  return (
    <footer className="disclaimer">
      <p>
        <strong>Estimates, not medical advice.</strong> Calorie and macro values can be
        wrong by 20–50% depending on evidence, hidden oils, recipe variation, and
        database gaps. Always review the itemized meal before saving.
      </p>
      <p>
        Allergen and ingredient flags are best-effort and not an allergy-safety
        guarantee. Do not use GramLens for clinical nutrition, diabetes management,
        eating-disorder treatment, or any condition requiring professional supervision.
      </p>
      <p>One meal is data, not a verdict. You can review and correct anything.</p>
      {showLinks ? (
        <p>
          <Link href="/privacy">Privacy</Link> · <Link href="/terms">Terms</Link> ·{" "}
          <Link href="/privacy#medical-disclaimer">Medical disclaimer</Link> ·{" "}
          <Link href="/settings">Settings</Link>
        </p>
      ) : null}
    </footer>
  );
}
