import { describe, expect, it } from "vitest";
import { MAX_PHOTOS_PER_MEAL, maxPhotosForScaleMode } from "./image";

describe("photo limits", () => {
  it("matches the API and Stage 1 contract cap", () => {
    expect(MAX_PHOTOS_PER_MEAL).toBe(8);
    expect(maxPhotosForScaleMode()).toBe(8);
    expect(maxPhotosForScaleMode()).toBe(8);
  });
});
