import type { ApiErrorDetail, ApiErrorResponse } from "../types/api";

const API_BASE = "/api/v1";
const TOKEN_STORAGE_KEY = "banking_access_token";

export class ApiClientError extends Error {
  status: number;
  code: string;
  details: ApiErrorDetail[];
  isNetworkError: boolean;

  constructor(params: {
    status: number;
    code: string;
    message: string;
    details?: ApiErrorDetail[];
    isNetworkError?: boolean;
  }) {
    super(params.message);
    this.name = "ApiClientError";
    this.status = params.status;
    this.code = params.code;
    this.details = params.details ?? [];
    this.isNetworkError = Boolean(params.isNetworkError);
  }
}

export function getStoredToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string): void {
  try {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } catch {
    // Ignore storage quota errors
  }
}

export function clearStoredToken(): void {
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
}

type UnauthorizedHandler = () => void;
let unauthorizedHandler: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(
  handler: UnauthorizedHandler | null,
): void {
  unauthorizedHandler = handler;
}

export interface ApiFetchOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  headers?: Record<string, string>;
  skipAuth?: boolean;
  skipUnauthorizedHandler?: boolean;
}

export async function apiFetch<T>(
  path: string,
  options: ApiFetchOptions = {},
): Promise<T> {
  const {
    method = "GET",
    body,
    headers = {},
    skipAuth = false,
    skipUnauthorizedHandler = false,
  } = options;

  const requestHeaders: Record<string, string> = {
    Accept: "application/json",
    ...headers,
  };

  if (body !== undefined) {
    requestHeaders["Content-Type"] = "application/json; charset=utf-8";
  }

  const token = skipAuth ? null : getStoredToken();
  if (token) {
    requestHeaders["Authorization"] = `Bearer ${token}`;
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      method,
      headers: requestHeaders,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiClientError({
      status: 0,
      code: "NETWORK_ERROR",
      message:
        "Unable to reach the banking server. Please check your connection and try again.",
      details: [],
      isNetworkError: true,
    });
  }

  const contentType = response.headers.get("content-type") ?? "";
  let parsed: unknown = null;
  if (contentType.includes("application/json")) {
    try {
      parsed = await response.json();
    } catch {
      parsed = null;
    }
  }

  if (!response.ok) {
    if (response.status === 401 && !skipUnauthorizedHandler && token) {
      clearStoredToken();
      unauthorizedHandler?.();
    }

    const apiError = (parsed as ApiErrorResponse | null)?.error;
    if (apiError && typeof apiError.message === "string") {
      throw new ApiClientError({
        status: response.status,
        code: apiError.code || `HTTP_${response.status}`,
        message: apiError.message,
        details: Array.isArray(apiError.details) ? apiError.details : [],
      });
    }

    throw new ApiClientError({
      status: response.status,
      code: `HTTP_${response.status}`,
      message: response.statusText || "An unexpected error occurred.",
      details: [],
    });
  }

  return parsed as T;
}
