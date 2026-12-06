let fallbackSequence = 0;

/**
 * Client id helper for local draft keys. Called from event handlers only.
 * crypto.randomUUID is available in modern Android Chrome; the counter is a
 * deterministic fallback for older embedded webviews.
 */
export function newId(prefix = "id"): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  fallbackSequence += 1;
  return `${prefix}-${fallbackSequence}`;
}
