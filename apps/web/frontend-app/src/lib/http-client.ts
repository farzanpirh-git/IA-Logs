import type { ApiErrorResponse, ApiFieldError } from "../types/common.dto";
import { clearSessionIfCurrent, currentSession } from "./auth";
import { config } from "./config";

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

type RequestOptions = Omit<RequestInit, "method" | "body" | "redirect"> & {
  method?: Method;
  body?: object;
};

interface HttpClientOptions {
  baseUrl?: string;
  fetcher?: typeof fetch;
  getAccessToken?: () => string | null | Promise<string | null>;
}

export class ApiError extends Error implements ApiErrorResponse {
  readonly code: string;
  readonly details?: ApiFieldError[];

  constructor(
    readonly status: number | null,
    response: ApiErrorResponse,
  ) {
    super(response.message);
    this.name = "ApiError";
    this.code = response.code;
    this.details = response.details;
  }
}

function record(value: unknown): Record<string, unknown> | undefined {
  return typeof value === "object" && value !== null
    ? (value as Record<string, unknown>)
    : undefined;
}

function fieldErrors(value: unknown): ApiFieldError[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap((entry: unknown) => {
    const field = record(entry);
    const path: unknown = field?.path ?? field?.loc;
    const message = field?.message ?? field?.msg;
    if (!Array.isArray(path) || typeof message !== "string") return [];
    const parts = path.filter(
      (part: unknown): part is string | number =>
        typeof part === "string" || typeof part === "number",
    );
    return parts.length === path.length ? [{ path: parts, message }] : [];
  });
}

async function normalizeError(response: Response): Promise<ApiError> {
  const text = await response.text().catch(() => "");
  let payload: unknown;
  try {
    payload = JSON.parse(text);
  } catch {
    payload = undefined;
  }

  const body = record(payload);
  const details = fieldErrors(body?.details ?? body?.detail);
  const message = [body?.message, body?.detail, payload].find(
    (value): value is string =>
      typeof value === "string" && value.trim() !== "",
  );
  const plainText = response.headers
    .get("content-type")
    ?.includes("text/plain");
  return new ApiError(response.status, {
    code:
      typeof body?.code === "string" ? body.code : "HTTP_" + response.status,
    message:
      message ||
      details[0]?.message ||
      (plainText && text.trim()) ||
      response.statusText ||
      "HTTP request failed.",
    ...(details.length ? { details } : {}),
  });
}

export function createHttpClient({
  baseUrl = config.apiUrl,
  fetcher = fetch,
  getAccessToken = () =>
    config.useMocks ? null : (currentSession()?.accessToken ?? null),
}: HttpClientOptions = {}) {
  function request(
    path: string,
    options: RequestOptions & { responseType: "empty" },
  ): Promise<void>;
  function request<T>(
    path: string,
    options?: RequestOptions & { responseType?: "json" },
  ): Promise<T>;
  async function request<T>(
    path: string,
    {
      method = "GET",
      body,
      responseType = "json",
      ...options
    }: RequestOptions & {
      responseType?: "json" | "empty";
    } = {},
  ): Promise<T | void> {
    const base = new URL(
      baseUrl.replace(/\/+$/, "") + "/",
      typeof window === "undefined" ? undefined : window.location.origin,
    );
    const url = new URL(path.replace(/^\/+/, ""), base);
    if (url.origin !== base.origin || !url.pathname.startsWith(base.pathname)) {
      throw new TypeError(
        "Request path must stay within the configured API base URL.",
      );
    }
    if (method === "GET" && body !== undefined) {
      throw new TypeError("GET requests do not accept a JSON body.");
    }

    const session = config.useMocks ? null : currentSession();
    const headers = new Headers(options.headers);
    if (method !== "GET" && session && !headers.has("X-CSRF-Token")) {
      headers.set("X-CSRF-Token", session.csrfToken);
    }
    if (!headers.has("Accept")) headers.set("Accept", "application/json");
    if (body !== undefined) headers.set("Content-Type", "application/json");
    const token = await getAccessToken?.();
    if (token && !headers.has("Authorization")) {
      headers.set("Authorization", "Bearer " + token);
    }

    const jsonBody = body === undefined ? undefined : JSON.stringify(body);
    let response: Response;
    try {
      response = await fetcher(url, {
        ...options,
        method,
        headers,
        redirect: "error",
        body: jsonBody,
      });
    } catch (error) {
      if (
        options.signal?.aborted ||
        (error instanceof Error && error.name === "AbortError")
      ) {
        throw error;
      }
      throw new ApiError(null, {
        code: "NETWORK_ERROR",
        message: "Could not reach the API.",
      });
    }

    if (!response.ok) {
      if (!config.useMocks && response.status === 401 && session)
        clearSessionIfCurrent(session);
      throw await normalizeError(response);
    }
    if (responseType === "empty") return;
    try {
      return (await response.json()) as T;
    } catch {
      throw new ApiError(response.status, {
        code: "INVALID_RESPONSE",
        message: "The API did not return valid JSON.",
      });
    }
  }

  function get<T>(
    path: string,
    options?: Omit<RequestOptions, "method" | "body">,
  ): Promise<T> {
    return request<T>(path, {
      credentials: "include",
      cache: "no-store",
      ...options,
      method: "GET",
    });
  }

  function write<T>(
    method: "POST" | "PUT" | "PATCH",
    path: string,
    body?: object,
  ): Promise<T> {
    return request<T>(path, {
      method,
      body,
      credentials: "include",
      cache: "no-store",
    });
  }
  function remove(
    path: string,
    method: "POST" | "DELETE" = "DELETE",
  ): Promise<void> {
    return request(path, {
      method,
      responseType: "empty",
      credentials: "include",
      cache: "no-store",
    });
  }

  return {
    get,
    request,
    post: <T>(path: string, body?: object) => write<T>("POST", path, body),
    put: <T>(path: string, body: object) => write<T>("PUT", path, body),
    patch: <T>(path: string, body: object) => write<T>("PATCH", path, body),
    delete: (path: string) => remove(path),
    postEmpty: (path: string) => remove(path, "POST"),
  };
}

export const httpClient = createHttpClient();
