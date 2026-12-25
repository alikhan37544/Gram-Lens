import type { Metadata } from "next";
import Link from "next/link";
import { Brand } from "@/components/Brand";
import { Disclaimer } from "@/components/Disclaimer";

export const metadata: Metadata = {
  title: "Terms of use",
  description:
    "GramLens terms: estimates not medical advice, your responsibility to review, third-party data, and provider terms.",
};

export default function TermsPage() {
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
          <p className="pageKicker">Terms</p>
          <h1>Terms of use</h1>
          <div className="legalMeta">
            Invite-only tester deployment · Updated 11 December 2026. Legal review is
            still required before any public launch.
          </div>

          <p>
            GramLens is a personal nutrition logging aid for home-cooked meals. By using
            it, you accept these terms. If you do not agree, do not use the app.
          </p>

          <h2>Estimates, not advice</h2>
          <p>
            GramLens provides estimates from photos, labels, portions, and third-party
            food composition data. It is not medical, dietary, allergen, or clinical
            advice, and it does not diagnose, treat, or manage any condition. Calorie and
            macro values can be wrong by 20–50% depending on evidence, hidden oils,
            recipe variation, and database gaps.
          </p>
          <p>
            Do not use GramLens for clinical nutrition, diabetes management,
            eating-disorder treatment, or any condition requiring professional
            supervision. Consult a registered dietitian or physician for personal advice.
          </p>

          <h2>Your responsibility</h2>
          <ul>
            <li>Review and correct items, grams, oil level, and labels before saving.</li>
            <li>Weigh food or check packaging when accuracy matters.</li>
            <li>Do not treat an estimate as a measurement or a verdict about your health.</li>
            <li>Do not upload other people’s personal data without their consent.</li>
          </ul>

          <h2>Allergens</h2>
          <p>
            Allergen and ingredient flags are best-effort and <strong>not</strong> an
            allergy-safety guarantee. Recipes, labels, and cross-contamination vary.
            Always check packaging and speak to a qualified professional for allergy
            decisions.
          </p>

          <h2>Data and third-party sources</h2>
          <p>
            Nutrition values may come from USDA FoodData Central, a small GramLens-curated
            baseline, labels, the operator’s privately licensed INDB/IFCT copies, Open
            Food Facts, or other sources. Values may be incomplete, outdated, or wrong.
            Public curated values are limited to USDA or the operator’s own
            recipes/measurements; INDB/IFCT are not redistributed. Data licences and
            attributions are documented in the repository.
          </p>

          <h2>Providers</h2>
          <p>
            Meal analysis may use DeepInfra as the primary provider and, only if the
            operator enables them, MiMo Token Plan or OpenCode Go as fallbacks. Each
            provider has its own terms and privacy practices. Do not use GramLens in a
            way that violates those terms, especially the coding-agent terms that apply
            to MiMo Token Plan and OpenCode Go.
          </p>

          <h2>Availability and warranties</h2>
          <p>
            The service is provided “as is” and “as available”, without warranties of any
            kind, express or implied, including accuracy, fitness for a particular
            purpose, or non-infringement. Analysis requires a connection; there is no
            offline sync or queue. The operator may change, suspend, or stop the service.
          </p>

          <h2>Limitation of liability</h2>
          <p>
            To the maximum extent permitted by law, the owner is not liable for decisions
            made from estimates, for data loss, or for indirect, incidental, special, or
            consequential damages arising from use of the app. This is an owner-operated,
            invite-only deployment, not a commercial clinical service.
          </p>

          <h2>Privacy</h2>
          <p>
            See the <Link href="/privacy">privacy notice</Link> for what is collected,
            provider processing, retention, export, and deletion. You can hide calories,
            pause the dashboard, export your data, or delete the account.
          </p>

          <h2>Changes</h2>
          <p>
            These terms may change as the app evolves. Continued use after a change means
            you accept the updated terms. Material changes should be surfaced in the app.
          </p>

          <h2>Safety resources</h2>
          <p>
            GramLens avoids deficit gamification and shame-based language. If tracking is
            stressful, pause it and talk to someone you trust. In India, Tele-MANAS is
            available on 14416 (toll-free, 24×7). Elsewhere,{" "}
            <a href="https://findahelpline.com" target="_blank" rel="noreferrer">
              findahelpline.com
            </a>{" "}
            lists local services.
          </p>

          <div className="legalFooter">
            <Link href="/privacy">Privacy notice</Link> · <Link href="/">Back to GramLens</Link>
          </div>
        </article>

        <Disclaimer showLinks={false} />
      </main>
    </div>
  );
}
