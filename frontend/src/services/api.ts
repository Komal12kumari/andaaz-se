/** Thin client for the FastAPI backend: session handling, the response envelope, and typed errors. */

const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const BASE = `${API_URL}/api/v1`;
const TOKEN_KEY = "virasat-session";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
  ) {
    super(message);
  }
}

type Envelope<T> =
  | { success: true; data: T; error: null }
  | { success: false; data: null; error: { code: string; message: string } };

async function send<T>(path: string, init: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, { ...init, signal: init.signal ?? AbortSignal.timeout(15_000) });
  } catch {
    throw new ApiError("Can’t reach the Virasat server. Check that the backend is running.", 0, "network_error");
  }
  const body = (await res.json().catch(() => null)) as Envelope<T> | null;
  if (body?.success) return body.data;
  throw new ApiError(body?.error?.message ?? `The server returned an error (${res.status}).`, res.status, body?.error?.code ?? "unknown_error");
}

let pendingSession: Promise<string> | null = null;

async function createSession(): Promise<string> {
  const create = async () => {
    // Another tab may have created one while we waited for the lock.
    const existing = localStorage.getItem(TOKEN_KEY);
    if (existing) return existing;
    const { token } = await send<{ token: string }>("/session", { method: "POST" }).catch((error: unknown) => {
      // This server has accounts, so there is no anonymous cookbook to open.
      if (error instanceof ApiError && error.code === "sign_in_required") window.location.replace("/sign-in");
      throw error;
    });
    localStorage.setItem(TOKEN_KEY, token);
    return token;
  };
  return navigator.locks ? navigator.locks.request(TOKEN_KEY, create) : create();
}

function getToken(): Promise<string> {
  const stored = localStorage.getItem(TOKEN_KEY);
  if (stored) return Promise.resolve(stored);
  pendingSession ??= createSession().finally(() => {
    pendingSession = null;
  });
  return pendingSession;
}

type Options = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  /** Sent as JSON, unless it is a Blob, which is sent as it is. */
  body?: unknown;
  timeoutMs?: number;
};

/** A request on behalf of the current demo session, creating the session on first use. */
export async function api<T>(path: string, { method = "GET", body, timeoutMs = 15_000 }: Options = {}): Promise<T> {
  const blob = body instanceof Blob ? body : null;
  const attempt = async (token: string) =>
    send<T>(path, {
      method,
      signal: AbortSignal.timeout(timeoutMs),
      headers: { Authorization: `Bearer ${token}`, ...(body !== undefined && { "Content-Type": blob ? blob.type : "application/json" }) },
      body: body === undefined ? undefined : (blob ?? JSON.stringify(body)),
    });

  const token = await getToken();
  try {
    return await attempt(token);
  } catch (error) {
    if (!(error instanceof ApiError) || error.status !== 401) throw error;
    // The server no longer knows this session (for example its data folder was reset).
    if (localStorage.getItem(TOKEN_KEY) === token) localStorage.removeItem(TOKEN_KEY);
    return attempt(await getToken());
  }
}

/** A request that needs no session. */
export function publicApi<T>(path: string, body?: unknown): Promise<T> {
  if (body === undefined) return send<T>(path, {});
  return send<T>(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
}

export function hasSession(): boolean {
  return localStorage.getItem(TOKEN_KEY) !== null;
}

export function startSession(token: string) {
  localStorage.setItem(TOKEN_KEY, token);
}

/** Ends the session on the server, then forgets it here. */
export async function endSession(): Promise<void> {
  const token = localStorage.getItem(TOKEN_KEY);
  if (!token) return;
  try {
    await send<null>("/auth/sign-out", { method: "POST", headers: { Authorization: `Bearer ${token}` } });
  } catch (error) {
    // A session the server already refuses is as signed out as it can be. Anything else must be reported.
    if (!(error instanceof ApiError) || error.status !== 401) throw error;
  }
  localStorage.removeItem(TOKEN_KEY);
}
