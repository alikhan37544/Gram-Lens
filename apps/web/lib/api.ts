import type {
  AnalyzeResponse,
  AuthConfig,
  AuthMeResponse,
  DemoResponse,
  FoodSearchItem,
  Job,
  KitchenwareItem,
  LoginResponse,
  Meal,
  MealCategory,
  MealPatch,
  MealSummary,
  MealsResponse,
  Per100g,
  PersonalFoodCreated,
  Profile,
  ProfilePatch,
  TodayResponse,
  WebLookupResponse,
  WebLookupStatus,
} from "./types";

const CSRF_COOKIE = "gramlens_csrf";
const UNSAFE_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export interface RequestOptions extends RequestInit {
  /** Do not redirect to /login on a 401 (used by the login page). */
  skipAuthRedirect?: boolean;
  /** Internal: prevents a CSRF retry loop. */
  skipCsrfRetry?: boolean;
}

type JsonRecord = Record<string, unknown>;

function isRecord(value: unknown): value is JsonRecord {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly retryable: boolean;
  readonly requestId?: string;
  readonly provider?: string;

  constructor(input: {
    code: string;
    message: string;
    status: number;
    retryable: boolean;
    requestId?: string;
    provider?: string;
  }) {
    super(input.message);
    this.name = "ApiError";
    this.code = input.code;
    this.status = input.status;
    this.retryable = input.retryable;
    this.requestId = input.requestId;
    this.provider = input.provider;
  }
}

interface ParsedError {
  code: string;
  message: string;
  retryable: boolean;
  request_id?: string;
  provider?: string;
}

export function fallbackErrorForStatus(status: number): ParsedError {
  switch (status) {
    case 400:
      return { code: "bad_request", message: "That request didn't look right.", retryable: false };
    case 401:
      return {
        code: "unauthorized",
        message: "Your session has expired. Please sign in again.",
        retryable: false,
      };
    case 403:
      return {
        code: "forbidden",
        message: "This action was blocked. Reload the page and try again.",
        retryable: false,
      };
    case 404:
      return { code: "not_found", message: "We couldn't find that.", retryable: false };
    case 409:
      return {
        code: "idempotency_conflict",
        message: "This draft was already submitted with different details.",
        retryable: false,
      };
    case 413:
      return {
        code: "payload_too_large",
        message: "That photo is too large. Try a smaller one.",
        retryable: false,
      };
    case 422:
      return {
        code: "schema_invalid",
        message: "We couldn't read the result. Try again.",
        retryable: false,
      };
    case 429:
      return {
        code: "rate_limited",
        message: "Too many requests. Wait a moment and try again.",
        retryable: true,
      };
    case 502:
      return {
        code: "provider_error",
        message: "Couldn't analyze the photo. Try again in a moment.",
        retryable: true,
      };
    case 504:
      return {
        code: "provider_timeout",
        message: "Analysis took too long. Try again.",
        retryable: true,
      };
    case 500:
      return {
        code: "internal_error",
        message: "Something went wrong on the server. Try again.",
        retryable: true,
      };
    default:
      return {
        code: "internal_error",
        message: "Something went wrong. Try again.",
        retryable: status >= 500,
      };
  }
}

/**
 * Parses the `{error:{code,message,retryable,request_id}}` envelope. Unknown
 * bodies fall back to a status-based, user-safe message.
 */
export function parseApiError(status: number, body: unknown): ApiError {
  const fallback = fallbackErrorForStatus(status);
  const envelope =
    isRecord(body) && isRecord(body.error) ? (body.error as JsonRecord) : null;

  if (envelope) {
    const code = typeof envelope.code === "string" ? envelope.code : fallback.code;
    const message =
      typeof envelope.message === "string" && envelope.message.trim()
        ? envelope.message
        : fallback.message;
    const retryable =
      typeof envelope.retryable === "boolean" ? envelope.retryable : fallback.retryable;
    return new ApiError({
      code,
      message,
      status,
      retryable,
      requestId:
        typeof envelope.request_id === "string" ? envelope.request_id : undefined,
      provider: typeof envelope.provider === "string" ? envelope.provider : undefined,
    });
  }

  return new ApiError({ ...fallback, status });
}

const FRIENDLY_MESSAGES: Record<string, string> = {
  unauthorized: "Please sign in again.",
  forbidden: "That didn't go through. Refresh and try again.",
  rate_limited: "Too many requests. Wait a minute, then try again.",
  provider_timeout: "Analysis took too long. Try again.",
  provider_error: "Couldn't analyze the photo. Try again.",
  schema_invalid: "We couldn't read the result. Try again.",
  idempotency_conflict: "This draft changed after submitting. Submit again.",
  payload_too_large: "That photo is too large. Try a smaller photo.",
  bad_request: "Check the form and try again.",
  not_found: "We couldn't find that. It may have been deleted.",
  internal_error: "Something went wrong. Try again.",
};

export function friendlyApiError(error: unknown, fallback = "Something went wrong. Try again."): string {
  if (error instanceof ApiError) {
    return FRIENDLY_MESSAGES[error.code] ?? error.message ?? fallback;
  }
  // A failed fetch is a connection problem, not useful copy for the user.
  if (error instanceof TypeError) return fallback;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") return null;
  const prefix = `${CSRF_COOKIE}=`;
  const entry = document.cookie
    .split(";")
    .map((part) => part.trim())
    .find((part) => part.startsWith(prefix));
  if (!entry) return null;
  try {
    return decodeURIComponent(entry.slice(prefix.length));
  } catch {
    return entry.slice(prefix.length);
  }
}

async function readBody(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}

let csrfBootstrap: Promise<string> | null = null;

async function bootstrapCsrf(): Promise<string> {
  const response = await fetch("/api/auth/csrf", {
    method: "GET",
    credentials: "include",
    cache: "no-store",
    headers: { Accept: "application/json" },
  });
  const body = await readBody(response);
  if (!response.ok) throw parseApiError(response.status, body);
  const token =
    isRecord(body) && typeof body.csrf_token === "string" ? body.csrf_token : null;
  if (!token) {
    throw new ApiError({
      code: "internal_error",
      message: "The server did not return a CSRF token.",
      status: response.status || 500,
      retryable: true,
    });
  }
  return token;
}

/** Reads the double-submit cookie, bootstrapping it with GET /api/auth/csrf. */export async function getCsrfToken(force = false): Promise<string> {
  if (!force) {
    const existing = readCsrfCookie();
    if (existing) return existing;
  }
  if (!csrfBootstrap) {
    csrfBootstrap = bootstrapCsrf().finally(() => {
      csrfBootstrap = null;
    });
  }
  return csrfBootstrap;
}

/** Explicit bootstrap used by the login screen. */
export async function getCsrf(): Promise<string> {
  return getCsrfToken(true);
}

function redirectToLogin(): void {
  if (typeof window === "undefined") return;
  const here = `${window.location.pathname}${window.location.search}`;
  if (window.location.pathname.startsWith("/login")) return;
  const next = encodeURIComponent(here);
  // A hard navigation clears client state after the session expires.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign(`/login?next=${next}`);
}

async function apiFetch<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const {
    skipAuthRedirect = false,
    skipCsrfRetry = false,
    ...init
  } = options;
  const method = (init.method ?? "GET").toUpperCase();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");

  const isFormData =
    typeof FormData !== "undefined" && init.body instanceof FormData;
  if (init.body != null && !isFormData && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const unsafe = UNSAFE_METHODS.has(method);
  if (unsafe) headers.set("X-CSRF-Token", await getCsrfToken());

  const doFetch = () =>
    fetch(path, {
      ...init,
      method,
      headers,
      credentials: "include",
      cache: "no-store",
    });

  let response = await doFetch();

  if (response.status === 403 && unsafe && !skipCsrfRetry) {
    // A stale cookie is the usual double-submit failure. Refresh once; the
    // server did not process the request, so retrying is safe.
    headers.set("X-CSRF-Token", await getCsrfToken(true));
    response = await doFetch();
  }

  const body = await readBody(response);

  if (response.status === 401 && !skipAuthRedirect) {
    redirectToLogin();
  }
  if (!response.ok) throw parseApiError(response.status, body);
  return body as T;
}

function unwrapRecord<T>(body: unknown, key: string): T {
  if (isRecord(body) && key in body) return body[key] as T;
  return body as T;
}

/* ------------------------------------------------------------------ Auth */

export function getMe(options: { skipAuthRedirect?: boolean } = {}): Promise<AuthMeResponse> {
  return apiFetch<AuthMeResponse>("/api/auth/me", {
    skipAuthRedirect: options.skipAuthRedirect ?? false,
  });
}

export function login(password: string): Promise<LoginResponse> {
  return apiFetch<LoginResponse>("/api/auth/login", {
    method: "POST",
    body: JSON.stringify({ password }),
    skipAuthRedirect: true,
  });
}

/** Which sign-in methods this server offers. Never throws in the UI path. */
export function getAuthConfig(): Promise<AuthConfig> {
  return apiFetch<AuthConfig>("/api/auth/config", { skipAuthRedirect: true });
}

/** Full-page navigation: the server sets the OAuth state cookie then redirects. */
export const GOOGLE_SIGN_IN_URL = "/api/auth/google/start";

export async function logout(): Promise<void> {
  await apiFetch<unknown>("/api/auth/logout", {
    method: "POST",
    skipAuthRedirect: true,
  });
}

/* ---------------------------------------------------------------- Meals */

export function analyzeMeal(form: FormData): Promise<AnalyzeResponse> {
  return apiFetch<AnalyzeResponse>("/api/meals/analyze", {
    method: "POST",
    body: form,
  });
}

export function getJob(jobId: string): Promise<Job> {
  return apiFetch<Job>(`/api/jobs/${encodeURIComponent(jobId)}`);
}

export function getMeal(mealId: string): Promise<Meal> {
  return apiFetch<unknown>(`/api/meals/${encodeURIComponent(mealId)}`).then((body) =>
    unwrapRecord<Meal>(body, "meal"),
  );
}

export function patchMeal(mealId: string, patch: MealPatch): Promise<Meal> {
  return apiFetch<unknown>(`/api/meals/${encodeURIComponent(mealId)}`, {
    method: "PATCH",
    body: JSON.stringify(patch),
  }).then((body) => unwrapRecord<Meal>(body, "meal"));
}

export async function deleteMeal(mealId: string): Promise<void> {
  await apiFetch<unknown>(`/api/meals/${encodeURIComponent(mealId)}`, {
    method: "DELETE",
  });
}

export function repeatMeal(mealId: string, eatenAt?: string): Promise<Meal> {
  return apiFetch<Meal>(`/api/meals/${encodeURIComponent(mealId)}/repeat`, {
    method: "POST",
    body: JSON.stringify(eatenAt ? { eaten_at: eatenAt } : {}),
  });
}

export function getToday(timeZone: string): Promise<TodayResponse> {
  return apiFetch<TodayResponse>(
    `/api/meals/today?tz=${encodeURIComponent(timeZone)}`,
  );
}

export function getMeals(
  limit = 50,
  offset = 0,
  mealCategory?: MealCategory,
): Promise<MealsResponse> {
  const categoryQuery = mealCategory
    ? `&meal_category=${encodeURIComponent(mealCategory)}`
    : "";
  return apiFetch<unknown>(
    `/api/meals?limit=${limit}&offset=${offset}${categoryQuery}`,
  ).then((body) => {
    if (Array.isArray(body)) return { meals: body as MealSummary[] };
    if (isRecord(body) && Array.isArray(body.meals)) {
      return {
        meals: body.meals as MealSummary[],
        has_more: body.has_more === true,
      };
    }
    return { meals: [], has_more: false };
  });
}

export function searchFoods(query: string): Promise<FoodSearchItem[]> {
  return apiFetch<unknown>(`/api/foods/search?q=${encodeURIComponent(query)}`).then(
    (body) => {
      if (Array.isArray(body)) return body as FoodSearchItem[];
      if (isRecord(body) && Array.isArray(body.items)) {
        return body.items as FoodSearchItem[];
      }
      return [];
    },
  );
}

/* ------------------------------------------------- Web lookup (ADR-022) */

export function getWebLookupStatus(): Promise<WebLookupStatus> {
  return apiFetch<WebLookupStatus>("/api/foods/web-status");
}

export function lookupWebFood(
  query: string,
  itemName?: string,
): Promise<WebLookupResponse> {
  return apiFetch<WebLookupResponse>("/api/foods/web-lookup", {
    method: "POST",
    body: JSON.stringify({ query, item_name: itemName || undefined }),
  });
}

export function createWebPersonalFood(input: {
  name: string;
  per_100g: Per100g;
  source_url: string;
}): Promise<PersonalFoodCreated> {
  return apiFetch<PersonalFoodCreated>("/api/foods/personal", {
    method: "POST",
    body: JSON.stringify({
      name: input.name,
      per_100g: input.per_100g,
      source: "web",
      source_url: input.source_url,
    }),
  });
}

export function approveDevice(userCode: string): Promise<{ ok: boolean; user_code: string }> {
  return apiFetch<{ ok: boolean; user_code: string }>("/api/auth/device/approve", {
    method: "POST",
    body: JSON.stringify({ user_code: userCode }),
  });
}

export function createDemoMeal(): Promise<DemoResponse> {
  return apiFetch<DemoResponse>("/api/meals/demo", { method: "POST" });
}

/* -------------------------------------------------- Profile & kitchenware */

export function getProfile(): Promise<Profile> {
  return apiFetch<unknown>("/api/profile").then((body) =>
    unwrapRecord<Profile>(body, "profile"),
  );
}

export function patchProfile(patch: ProfilePatch): Promise<Profile> {
  return apiFetch<unknown>("/api/profile", {
    method: "PATCH",
    body: JSON.stringify(patch),
  }).then((body) => unwrapRecord<Profile>(body, "profile"));
}

function normalizeKitchenware(body: unknown): KitchenwareItem[] {
  if (Array.isArray(body)) return body as KitchenwareItem[];
  if (isRecord(body)) {
    if (Array.isArray(body.items)) return body.items as KitchenwareItem[];
    if (Array.isArray(body.kitchenware)) {
      return body.kitchenware as KitchenwareItem[];
    }
  }
  return [];
}

export function getKitchenware(): Promise<KitchenwareItem[]> {
  return apiFetch<unknown>("/api/profile/kitchenware").then(normalizeKitchenware);
}

export function putKitchenware(items: KitchenwareItem[]): Promise<KitchenwareItem[]> {
  return apiFetch<unknown>("/api/profile/kitchenware", {
    method: "PUT",
    body: JSON.stringify({ items }),
  }).then(normalizeKitchenware);
}

/* ------------------------------------------------------- Export / delete */

export function exportUrl(includePhotos = false): string {
  return `/api/export?photos=${includePhotos ? "1" : "0"}`;
}

export async function deleteAccount(password: string, confirm: string): Promise<void> {
  await apiFetch<unknown>("/api/me", {
    method: "DELETE",
    body: JSON.stringify({ password, confirm }),
  });
}
