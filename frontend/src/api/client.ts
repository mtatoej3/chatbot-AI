import { useAuthStore } from '../store/auth';
import type { Problem, TokenResponse } from '../types/api';

export const API_BASE = '/api/v1';

export class ApiError extends Error {
  readonly status: number;
  readonly problem: Problem;

  constructor(problem: Problem) {
    super(problem.detail || problem.title);
    this.status = problem.status;
    this.problem = problem;
  }
}

async function toApiError(res: Response): Promise<ApiError> {
  let problem: Problem = { type: 'about:blank', title: res.statusText, status: res.status, detail: res.statusText };
  try {
    const body = await res.json();
    problem = { ...problem, ...body };
  } catch {
    /* corpo non JSON */
  }
  return new ApiError(problem);
}

let refreshing: Promise<boolean> | null = null;

async function refreshTokens(): Promise<boolean> {
  const { refreshToken, setSession, logout } = useAuthStore.getState();
  if (!refreshToken) return false;
  refreshing ??= (async () => {
    try {
      const res = await fetch(`${window.location.origin}${API_BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!res.ok) {
        logout();
        return false;
      }
      setSession((await res.json()) as TokenResponse);
      return true;
    } catch {
      return false;
    } finally {
      refreshing = null;
    }
  })();
  return refreshing;
}

export interface ApiInit extends Omit<RequestInit, 'body'> {
  json?: unknown;
  body?: BodyInit;
}

/** fetch verso il gateway con JWT, rinnovo automatico del token e errori Problem Details. */
export async function apiFetch(path: string, init: ApiInit = {}, retry = true): Promise<Response> {
  const { json, headers, ...rest } = init;
  const h = new Headers(headers);
  const token = useAuthStore.getState().accessToken;
  if (token) h.set('Authorization', `Bearer ${token}`);
  let body = init.body;
  if (json !== undefined) {
    h.set('Content-Type', 'application/json');
    body = JSON.stringify(json);
  }
  const res = await fetch(`${window.location.origin}${API_BASE}${path}`, { ...rest, headers: h, body });
  if (res.status === 401 && retry && !path.startsWith('/auth/')) {
    if (await refreshTokens()) return apiFetch(path, init, false);
    useAuthStore.getState().logout();
  }
  if (!res.ok) throw await toApiError(res);
  return res;
}

export async function api<T>(path: string, init: ApiInit = {}): Promise<T> {
  const res = await apiFetch(path, init);
  if (res.status === 204 || res.headers.get('content-length') === '0') return undefined as T;
  return (await res.json()) as T;
}

type QueryValue = string | number | boolean | null | undefined | (string | number)[];

/** Costruisce la query string; gli array diventano parametri ripetuti (?tag=a&tag=b). */
export function qs(params: Record<string, QueryValue>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue;
    if (Array.isArray(v)) v.forEach((x) => sp.append(k, String(x)));
    else sp.append(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : '';
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.problem.detail || err.problem.title;
  if (err instanceof Error) return err.message;
  return 'Errore imprevisto';
}
