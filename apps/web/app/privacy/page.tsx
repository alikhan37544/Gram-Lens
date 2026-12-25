import type { Metadata } from "next";
import Link from "next/link";
import { Brand } from "@/components/Brand";
import { Disclaimer } from "@/components/Disclaimer";

export const metadata: Metadata = {
  title: "Privacy notice",
  description:
    "What GramLens collects, why, which providers process meal photos, and how to export or delete your data.",
};

export default function PrivacyPage() {
  return (
    <div className="legalShell">
      <main id="main">
        <header className="legalHeader">
          <Brand subtitle="Personal nutrition log" />
          <Link className="btn btnGhost btnSmall" href="/">
            Back to app
          </Link>
        </header>

        <article className="legalBody">
          <p className="pageKicker">Privacy</p>
          <h1>Privacy notice</h1>
          <div className="legalMeta">
            Invite-only tester deployment · Updated 11 December 2026. Legal review is
            still required before any public launch. Access is limited to accounts the
            owner invites.
          </div>

          <p>
            GramLens is a personal nutrition logging aid. This notice explains what the
            app stores, why it stores it, which third parties may process a meal photo,
            and how you can export or delete everything. It is written to match the app
            you are using, not as a generic template.
          </p>

          <h2>What we collect</h2>
          <ul>
            <li>Meal photos, their evidence role (top-down, 45°, scale, label), and capture time.</li>
            <li>Optional meal notes, draft and saved items, grams, eaten fractions, oil level, corrections, and totals.</li>
            <li>Kitchenware profile: label, dimensions, volume, fill fraction, and tare weight.</li>
            <li>Account and session data, plus operational logs such as request ID, provider, latency, token counts, and cost.</li>
            <li>
              We do <strong>not</strong> intentionally collect GPS. EXIF GPS is stripped
              during upload processing; photos are re-encoded before they leave the
              device where the browser supports it.
            </li>
          </ul>

          <h2>Why we use it</h2>
          <ul>
            <li>To analyze a meal and return a reviewable draft.</li>
            <li>To save and edit meals and improve your personal food cache.</li>
            <li>To build a private evaluation/gold set for accuracy and regression testing.</li>
            <li>To operate, secure, and debug the service.</li>
          </ul>
          <p>
            Meal photos are not used to train a public model. They are not sold. There is
            no advertising, barcode lookup, health-platform sync, or web search in this
            MVP.
          </p>

          <h2>Providers that may process photos</h2>
          <p>
            <strong>Primary: DeepInfra</strong> hosts the configured DeepSeek vision
            model. DeepInfra states zero data retention by default for ordinary directly
            hosted inference and no training on API data, subject to its terms and
            stated exceptions. Its data centres are in the US. DeepInfra is still a
            third-party processor; review its terms and data processing addendum before
            relying on it.
          </p>
          <p>
            <strong>Optional fallbacks:</strong> MiMo Token Plan (Singapore endpoint,
            credit-based coding-tool terms) and OpenCode Go (restricted to the DeepSeek
            model, Go workspace privacy settings). Fallbacks are opt-in and disabled by
            default in the committed template. If the operator enables them, a failed
            request may be sent to the next provider. The meal record shows the provider
            actually used and whether a fallback occurred.
          </p>
          <p>
            <strong>Sign-in:</strong> Google OAuth receives your sign-in request and
            returns your email and account subject. No meal data is sent to Google. Linking
            the Android app uses a short code: the server stores only a hash of it, and it
            is single-use and expires after 10 minutes.
          </p>
          <p>
            <strong>Web lookup is off by default.</strong> If the operator enables it, an
            unresolved food name is sent as a text query to a search provider. Meal photos
            are never sent, and results appear only as review candidates with their source
            URL. Notes and OCR text are treated as data, not instructions.
          </p>

          <h2>Retention</h2>
          <ul>
            <li>Raw photos and derived meal data: retained until you delete the meal or the account. Phase 1 has no automatic retention purge.</li>
            <li>Deleting a meal removes its photos, items, traces, corrections, jobs, and raw eval response immediately.</li>
            <li>No automated backup is configured yet. Export your data before destructive maintenance.</li>
            <li>Operational logs: retained only as long as needed to operate and debug the service.</li>
          </ul>

          <h2>Your choices</h2>
          <ul>
            <li>Hide calorie numbers across the dashboard, meal cards, and review.</li>
            <li>Pause the dashboard on this device without deleting data.</li>
            <li>Export profile, kitchenware, meals, items, corrections, and personal foods as JSON/CSV, optionally with photos.</li>
            <li>Delete an individual meal (including its photos) or delete the entire account and data.</li>
            <li>Ask the operator to disable provider fallbacks.</li>
          </ul>

          <h2>Security</h2>
          <p>
            The app uses HTTPS in deployment, an HTTP-only session cookie, Argon2id
            password hashing, and CSRF double-submit protection. TOTP is Phase 3.
            Provider keys are server-side only and are never put in client bundles or{" "}
            <code>NEXT_PUBLIC_*</code> variables. Uploads are validated and re-encoded.
            No error-reporting SDK is configured in Phase 1; server logs redact keys and
            request bodies.
          </p>

          <h2>Contact and grievance</h2>
          <p>
            This is an owner-operated, invite-only deployment. Contact the owner through
            the same private channel you use to access it. Accounts are isolated per user;
            only the owner sees account metadata (email, role, status), never another
            tester&apos;s meals. Before any public launch the operator must add a named
            privacy/grievance contact and complete a DPDP readiness review.
          </p>

          <h2>Eating-disorder safety</h2>
          <p>
            GramLens is a logging aid, not a weight-loss coach. It avoids deficit
            gamification, streaks, “burn it off” copy, and shame-based notifications.
            You can hide calories or pause the dashboard at any time. If tracking is
            stressful, pause it and talk to someone you trust. In India, Tele-MANAS is
            available on 14416 (toll-free, 24×7). Elsewhere,{" "}
            <a href="https://findahelpline.com" target="_blank" rel="noreferrer">
              findahelpline.com
            </a>{" "}
            lists local services.
          </p>

          <h2 id="medical-disclaimer">Medical disclaimer</h2>
          <p>
            GramLens produces estimates, not medical advice, diagnosis, or treatment. It
            is not for clinical nutrition, diabetes management, eating-disorder
            treatment, or any condition requiring professional supervision. Allergen and
            ingredient flags are best-effort and not an allergy-safety guarantee. Always
            review the itemized meal before saving.
          </p>

          <div className="legalFooter">
            <Link href="/terms">Terms of use</Link> · <Link href="/">Back to GramLens</Link>
          </div>
        </article>

        <Disclaimer showLinks={false} />
      </main>
    </div>
  );
}
