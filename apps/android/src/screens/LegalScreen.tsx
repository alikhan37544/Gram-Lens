import { Text, View } from 'nitro-ui-renderer'
import type { StackNavigationProp } from 'nitro-ui-navigation'
import { Button, Divider, Header, Page, Pressable } from '../components/ui'
import { colors } from '../theme'
import type { RootStackParamList } from '../navigation'

type Navigation = StackNavigationProp<RootStackParamList, 'Legal'>

function Heading({ children }: { children: string }) {
  return (
    <Text fontSize={19} fontWeight="bold" color={colors.ink} layout={{ marginTop: 20, marginBottom: 6 }}>
      {children}
    </Text>
  )
}

function Body({ children }: { children: string }) {
  return (
    <Text fontSize={14} color={colors.inkSoft} lineHeight={22} layout={{ marginBottom: 10 }}>
      {children}
    </Text>
  )
}

export function LegalScreen({
  navigation,
  route,
}: {
  navigation: Navigation
  route: { params: RootStackParamList['Legal'] }
}) {
  const kind = route.params.kind
  return (
    <Page bottomPadding={40}>
      <Pressable onPress={() => navigation.goBack()} layout={{ minHeight: 44, justifyContent: 'center', marginBottom: 6 }}>
        <Text fontSize={14} fontWeight="bold" color={colors.brand}>
          ‹ Back to settings
        </Text>
      </Pressable>

      <Header
        kicker={kind === 'privacy' ? 'Privacy' : 'Terms'}
        title={kind === 'privacy' ? 'Privacy notice' : 'Terms of use'}
        subtitle="Draft for the single-user MVP · Updated 6 December 2026. Legal review is required before sharing or public launch."
      />

      {kind === 'privacy' ? (
        <View>
          <Body>
            GramLens is a personal nutrition logging aid. This notice explains what the app stores,
            why, which third parties may process a meal photo, and how to export or delete it.
          </Body>
          <Heading>What we collect</Heading>
          <Body>
            Meal photos and their evidence role, optional notes, items, grams, eaten fractions, oil
            level, corrections, totals, kitchenware settings, goals, and session/operational data.
            EXIF GPS is stripped from the Android camera-roll copy when it is re-encoded. No
            advertising or analytics SDK is included.
          </Body>
          <Heading>Why we use it</Heading>
          <Body>
            To analyze a meal, return a reviewable draft, save edits, improve your private food cache,
            and operate the service. Meal photos are not used to train a public model and are not
            sold.
          </Body>
          <Heading>Providers that may process photos</Heading>
          <Body>
            The server's configured primary is DeepInfra (DeepSeek vision model), with optional
            MiMo Token Plan or OpenCode Go fallbacks only if the operator enables them. A meal record
            shows the provider actually used and whether a fallback occurred. Web search is disabled
            in this MVP.
          </Body>
          <Heading>Retention</Heading>
          <Body>
            Raw photos default to 90 days, configurable by the operator. Derived meal JSON,
            corrections, and evaluation records stay for the personal gold set until deleted.
            Backups purge on the runbook schedule, not instantly.
          </Body>
          <Heading>Your choices</Heading>
          <Body>
            Hide calorie numbers, export profile/meals/items/corrections/foods as JSON, delete an
            individual meal including photos, or delete the whole account and data in Settings. Ask
            the operator to disable provider fallbacks at any time.
          </Body>
          <Heading>Security</Heading>
          <Body>
            HTTPS in deployment, HTTP-only session cookie, Argon2id password hashing, CSRF
            double-submit, and optional TOTP. Provider keys are server-side only. The Android client
            keeps its session in app-private storage, which is not encrypted at rest; use a device
            lock and avoid shared or rooted devices.
          </Body>
          <Heading>Eating-disorder safety</Heading>
          <Body>
            GramLens is a logging aid, not a weight-loss coach. It avoids streaks, deficit
            gamification, and “burn it off” language. Hide calories or pause at any time. In India,
            Tele-MANAS is available on 14416 (toll-free, 24×7). Elsewhere, findahelpline.com lists
            local services.
          </Body>
          <Heading>Medical disclaimer</Heading>
          <Body>
            Estimates, not medical advice, diagnosis, or treatment. Not for clinical nutrition,
            diabetes management, eating-disorder treatment, or any condition requiring professional
            supervision. Allergen and ingredient flags are best-effort, not an allergy-safety
            guarantee. Review the itemized meal before saving.
          </Body>
        </View>
      ) : (
        <View>
          <Body>
            GramLens is a personal nutrition logging aid for home-cooked meals. By using it, you
            accept these terms. If you do not agree, do not use the app.
          </Body>
          <Heading>Estimates, not advice</Heading>
          <Body>
            Values come from photos, labels, portions, and food composition data. They are not
            medical, dietary, allergen, or clinical advice. Calorie and macro values can be wrong by
            20–50% depending on evidence, hidden oils, recipe variation, and database gaps. Do not
            use GramLens for clinical nutrition, diabetes management, eating-disorder treatment, or
            any condition requiring professional supervision.
          </Body>
          <Heading>Your responsibility</Heading>
          <Body>
            Review and correct items, grams, oil level, and labels before saving. Weigh food or check
            packaging when accuracy matters. Do not treat an estimate as a measurement or a verdict
            about your health. Do not upload other people's data without consent.
          </Body>
          <Heading>Allergens</Heading>
          <Body>
            Allergen and ingredient flags are best-effort and not an allergy-safety guarantee.
            Recipes, labels, and cross-contamination vary. Always check packaging and speak to a
            qualified professional for allergy decisions.
          </Body>
          <Heading>Data and third-party sources</Heading>
          <Body>
            Nutrition values may come from USDA FoodData Central, a GramLens-curated baseline,
            labels, privately licensed INDB/IFCT copies held by the operator, Open Food Facts, or
            other sources. Values may be incomplete, outdated, or wrong. INDB/IFCT data is not
            redistributed.
          </Body>
          <Heading>Providers</Heading>
          <Body>
            Meal analysis may use DeepInfra and, only if enabled, MiMo Token Plan or OpenCode Go
            fallbacks. Each provider has its own terms and privacy practices. Do not use GramLens in
            a way that violates those terms.
          </Body>
          <Heading>Availability and liability</Heading>
          <Body>
            The service is provided “as is” and “as available”, without warranties of accuracy,
            fitness, or non-infringement. Analysis requires a connection; there is no offline sync.
            To the maximum extent permitted by law, the owner is not liable for decisions made from
            estimates, data loss, or indirect damages. This is a personal, single-user deployment,
            not a commercial clinical service.
          </Body>
          <Heading>Safety resources</Heading>
          <Body>
            GramLens avoids deficit gamification and shame-based language. If tracking is stressful,
            pause it and talk to someone you trust. In India, Tele-MANAS: 14416 (toll-free, 24×7).
            Elsewhere, findahelpline.com lists local services.
          </Body>
        </View>
      )}

      <Divider />
      <Button label="Back" variant="secondary" onPress={() => navigation.goBack()} />
    </Page>
  )
}
