# Eating-Disorder Guardrails

GramLens is a logging aid, not a weight-loss coach. These guardrails are required in the MVP UI and copy.

## UI

- A **“Hide calorie numbers”** setting that replaces kcal with qualitative ranges/states.
- No “burn it off,” “earn your food,” “guilt,” “cheat meal,” or streak-shaming language.
- No aggressive deficit defaults; show a maintenance range and let the user choose.
- No notifications that shame a missed log or a high-calorie day.
- A “pause tracking” option that hides the dashboard without deleting data.
- A visible link to the medical disclaimer and crisis resources.

## Copy

- “Estimates, not medical advice.”
- “One meal is data, not a verdict.”
- “You can review and correct anything.”
- “If tracking is stressful, pause it and talk to someone you trust.”

## Safety

- If the user enters an extremely low daily target, show a gentle warning and do not gamify it.
- Do not target minors; if the product is shared, add age gating and parental consent.
- Provide crisis resources appropriate to the user’s region (placeholder until localization).
- Escalate to professional help language; never diagnose.

## Engineering

- Do not add calorie-deficit celebrations, “burn” integrations, or weight-loss leaderboards without an explicit safety review.
- Keep a `hide_calories` profile flag and honor it across dashboard, cards, and export defaults.
