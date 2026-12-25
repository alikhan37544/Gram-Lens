import { describe, expect, it } from "vitest";
import {
  ApiError,
  fallbackErrorForStatus,
  friendlyApiError,
  parseApiError,
} from "./api";

describe("parseApiError", () => {
  it("parses the standard error envelope", () => {
    const error = parseApiError(502, {
      error: {
        code: "provider_timeout",
        message: "Primary timed out.",
        retryable: true,
        request_id: "req_123",
        provider: "deepinfra",
      },
    });

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toBeInstanceOf(Error);
    expect(error).toMatchObject({
      code: "provider_timeout",
      message: "Primary timed out.",
      status: 502,
      retryable: true,
      requestId: "req_123",
      provider: "deepinfra",
    });
  });

  it("falls back for non-JSON or missing error bodies", () => {
    expect(parseApiError(500, null)).toMatchObject({
      code: "internal_error",
      status: 500,
      retryable: true,
    });
    expect(parseApiError(413, "too big")).toMatchObject({
      code: "payload_too_large",
      retryable: false,
    });
  });

  it("fills a safe message when the envelope message is blank", () => {
    expect(
      parseApiError(401, { error: { code: "unauthorized", message: "  " } }),
    ).toMatchObject({
      code: "unauthorized",
      message: "Your session has expired. Please sign in again.",
      retryable: false,
    });
  });

  it("does not trust a non-boolean retryable", () => {
    expect(
      parseApiError(429, {
        error: { code: "rate_limited", message: "Slow down", retryable: "yes" },
      }).retryable,
    ).toBe(true);
  });
});

describe("fallbackErrorForStatus", () => {
  it("maps retryable vs non-retryable statuses", () => {
    expect(fallbackErrorForStatus(429)).toMatchObject({
      code: "rate_limited",
      retryable: true,
    });
    expect(fallbackErrorForStatus(409)).toMatchObject({
      code: "idempotency_conflict",
      retryable: false,
    });
    expect(fallbackErrorForStatus(504)).toMatchObject({
      code: "provider_timeout",
      retryable: true,
    });
  });
});

describe("friendlyApiError", () => {
  it("prefers calm, actionable copy for known codes", () => {
    const error = new ApiError({
      code: "provider_timeout",
      message: "raw upstream detail",
      status: 504,
      retryable: true,
    });
    expect(friendlyApiError(error)).toBe("Analysis took too long. Try again.");
  });

  it("falls back for unknown values and network errors", () => {
    expect(friendlyApiError("nope", "Try later")).toBe("Try later");
    expect(friendlyApiError(new TypeError("Failed to fetch"), "Check connection")).toBe(
      "Check connection",
    );
  });
});
