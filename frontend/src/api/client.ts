export const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000/api/v1';

// NOTE (Security Trade-off): Storing JWT tokens in localStorage is required for
// decoupled SPA / Capacitor WebView clients without cookie/CSRF infrastructure,
// which assumes strict XSS hygiene across the frontend.
const ACCESS_TOKEN_KEY = 'mandimitra_access_token';
const REFRESH_TOKEN_KEY = 'mandimitra_refresh_token';

export interface ApiValidationError {
  field: string;
  message: string;
  type: string;
}

export class ApiError extends Error {
  status: number;
  code: string;
  errors: ApiValidationError[] | null;

  constructor(
    message: string,
    status: number,
    code = 'API_ERROR',
    errors: ApiValidationError[] | null = null
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.errors = errors;
  }
}

export function getStoredAccessToken(): string | null {
  try {
    return localStorage.getItem(ACCESS_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function getStoredRefreshToken(): string | null {
  try {
    return localStorage.getItem(REFRESH_TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredTokens(accessToken: string, refreshToken: string): void {
  try {
    localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
    localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
  } catch {
    // Ignore storage write errors
  }
}

export function clearStoredTokens(): void {
  try {
    localStorage.removeItem(ACCESS_TOKEN_KEY);
    localStorage.removeItem(REFRESH_TOKEN_KEY);
  } catch {
    // Ignore storage remove errors
  }
}

type AuthFailureListener = () => void;
let authFailureListener: AuthFailureListener | null = null;

export function registerAuthFailureListener(listener: AuthFailureListener | null): void {
  authFailureListener = listener;
}

function notifyAuthFailure(): void {
  clearStoredTokens();
  authFailureListener?.();
}

interface RefreshOutcome {
  accessToken: string | null;
  definitivelyRejected: boolean;
}

let refreshPromise: Promise<RefreshOutcome> | null = null;

async function attemptTokenRefresh(): Promise<RefreshOutcome> {
  const refreshToken = getStoredRefreshToken();
  if (!refreshToken) {
    return { accessToken: null, definitivelyRejected: true };
  }

  if (!refreshPromise) {
    refreshPromise = (async (): Promise<RefreshOutcome> => {
      try {
        const res = await fetch(`${API_BASE_URL}/auth/refresh`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refreshToken }),
        });
        if (res.status === 401 || res.status === 403) {
          notifyAuthFailure();
          return { accessToken: null, definitivelyRejected: true };
        }
        if (!res.ok) {
          // Transient 5xx/gateway failure: do not log the user out
          return { accessToken: null, definitivelyRejected: false };
        }
        const data = (await res.json()) as {
          access_token: string;
          refresh_token: string;
        };
        setStoredTokens(data.access_token, data.refresh_token);
        return { accessToken: data.access_token, definitivelyRejected: false };
      } catch {
        // Network outage: do not loop, and do not wipe tokens on transient offline error
        return { accessToken: null, definitivelyRejected: false };
      } finally {
        refreshPromise = null;
      }
    })();
  }

  return refreshPromise;
}

export async function apiFetchRaw(
  path: string,
  options: RequestInit = {},
  retryOnUnauthorized = true
): Promise<Response> {
  const headers = new Headers(options.headers);
  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
  if (!headers.has('Content-Type') && options.body && !isFormData) {
    headers.set('Content-Type', 'application/json');
  }

  const requestAccessToken = getStoredAccessToken();
  if (requestAccessToken && !headers.has('Authorization')) {
    headers.set('Authorization', `Bearer ${requestAccessToken}`);
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new ApiError(
      'Unable to reach the Agrimart backend server. Please verify the API is running.',
      0,
      'NETWORK_ERROR'
    );
  }

  const isAuthEndpoint =
    path.startsWith('/auth/login') ||
    path.startsWith('/auth/register') ||
    path.startsWith('/auth/refresh');

  if (response.status === 401 && retryOnUnauthorized && !isAuthEndpoint) {
    const latestAccessToken = getStoredAccessToken();

    // If a concurrent request already rotated the token while this request was in flight,
    // retry directly with the newest access token instead of re-submitting the old refresh token.
    if (latestAccessToken && requestAccessToken && latestAccessToken !== requestAccessToken) {
      const retryHeaders = new Headers(options.headers);
      if (!retryHeaders.has('Content-Type') && options.body && !isFormData) {
        retryHeaders.set('Content-Type', 'application/json');
      }
      retryHeaders.set('Authorization', `Bearer ${latestAccessToken}`);
      return apiFetchRaw(path, { ...options, headers: retryHeaders }, false);
    }

    const outcome = await attemptTokenRefresh();
    if (outcome.accessToken) {
      const retryHeaders = new Headers(options.headers);
      if (!retryHeaders.has('Content-Type') && options.body && !isFormData) {
        retryHeaders.set('Content-Type', 'application/json');
      }
      retryHeaders.set('Authorization', `Bearer ${outcome.accessToken}`);
      return apiFetchRaw(path, { ...options, headers: retryHeaders }, false);
    }

    if (outcome.definitivelyRejected) {
      notifyAuthFailure();
    }
  } else if (response.status === 401 && !retryOnUnauthorized && !isAuthEndpoint) {
    // Retried request with freshly rotated token still returned 401 -> force clean sign out
    notifyAuthFailure();
  }

  return response;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  retryOnUnauthorized = true
): Promise<T> {
  const response = await apiFetchRaw(path, options, retryOnUnauthorized);

  if (response.status === 204) {
    // 204 No Content endpoints (e.g. DELETE /ai/sessions/{id} and
    // DELETE /price-alerts/{id}) intentionally return no body.
    return undefined as T;
  }

  const text = await response.text();
  let parsed: Record<string, unknown> | null = null;
  if (text) {
    try {
      parsed = JSON.parse(text) as Record<string, unknown>;
    } catch {
      if (response.ok) {
        throw new ApiError(
          'The server returned a successful response that was not valid JSON.',
          response.status,
          'INVALID_RESPONSE'
        );
      }
      parsed = null;
    }
  }

  if (!response.ok) {
    const detail =
      typeof parsed?.detail === 'string'
        ? parsed.detail
        : `Request failed with status ${response.status}`;
    const code = typeof parsed?.code === 'string' ? parsed.code : `HTTP_${response.status}`;
    const errors = Array.isArray(parsed?.errors)
      ? (parsed.errors as ApiValidationError[])
      : null;
    throw new ApiError(detail, response.status, code, errors);
  }

  if (text === '') {
    // Successful endpoints that legitimately return an empty body map to
    // undefined rather than a silently fabricated empty object.
    return undefined as T;
  }

  return parsed as T;
}
