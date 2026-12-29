import { loginPath } from "@/lib/login-path";

const API_PREFIX = "/api/v1";
const UNEXPECTED = "Unexpected response from the server. Try again.";

export type ErrorDetail = { field: string; issue: string };

/** A failed request, as described in API_CONTRACTS §1.2. `status` is 0 when no response arrived. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
    readonly details: ErrorDetail[] = [],
    readonly requestId?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Options = {
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
  /** Off for the login itself, where 401 means wrong credentials. */
  redirectToLogin?: boolean;
};

/** Calls the backend. An expired session sends the user to the login. */
export async function api<T = void>(path: string, options: Options = {}): Promise<T> {
  const { method = "GET", body, signal, redirectToLogin = true } = options;
  const headers = new Headers({ Accept: "application/json" });
  if (method !== "GET") headers.set("X-Qorvexa-CSRF", "1");
  if (body !== undefined) headers.set("Content-Type", "application/json");

  const response = await send(path, { method, headers, signal, body: JSON.stringify(body) });
  if (response.ok) return (await readJson(response)) as T;

  if (response.status === 401 && redirectToLogin) {
    window.location.assign(loginPath(window.location.pathname + window.location.search));
  }
  throw toApiError(response.status, await readJson(response));
}

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(API_PREFIX + path, init);
  } catch (error) {
    if (init.signal?.aborted) throw error;
    throw new ApiError(0, "network_error", "The server cannot be reached. Try again.");
  }
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (text === "") return undefined;
  try {
    return JSON.parse(text);
  } catch {
    // For example, the HTML error page of a reverse proxy.
    if (!response.ok) return undefined;
    throw new ApiError(response.status, "invalid_response", UNEXPECTED);
  }
}

type ErrorBody = {
  error?: { code?: string; message?: string; details?: ErrorDetail[] | null };
  request_id?: string;
};

function toApiError(status: number, body: unknown): ApiError {
  const { error, request_id: requestId } = (body ?? {}) as ErrorBody;
  return new ApiError(
    status,
    error?.code ?? "unknown",
    error?.message ?? UNEXPECTED,
    error?.details ?? [],
    requestId,
  );
}

/** A message that is safe to show for anything that `api` can throw. */
export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong. Try again.";
}

/** Validation issues by field name, to show each one next to its input. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (!(error instanceof ApiError)) return {};
  return Object.fromEntries(error.details.map(({ field, issue }) => [field, issue]));
}
