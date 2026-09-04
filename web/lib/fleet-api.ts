/**
 * The console's client for the fleet API.
 *
 * Calls the Next server's proxy at `/api/fleet/*`, never the backend directly.
 * There is no token here and no way to obtain one: the session lives in an
 * httpOnly cookie the browser attaches automatically and this code cannot
 * read. That absence is the point — compare `lib/api.ts`, which had to hold a
 * bearer token because a static site had no server to hold one for it.
 *
 * `ApiError` is imported rather than redefined: the whole repo pattern-matches
 * on `instanceof ApiError`, and the proxy passes the backend's envelope
 * through unchanged, so there is exactly one error shape to handle.
 */
import { ApiError } from "@/lib/api";

export { ApiError };

type RequestOptions = {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
};

/**
 * One call through the proxy.
 *
 * Note the trailing slash. `trailingSlash: true` in next.config.ts applies to
 * route handlers as well as pages, so `/api/fleet/jobs` would 308 to
 * `/api/fleet/jobs/` — correct, but a wasted round trip on every request.
 * Building the slash in here means the console never pays for it.
 */
export async function fleetRequest<T>(
  path: string,
  { method = "GET", body }: RequestOptions = {},
): Promise<T> {
  const clean = path.replace(/^\/+|\/+$/g, "");
  const [route, query] = clean.split("?");

  let response: Response;
  try {
    response = await fetch(`/api/fleet/${route}/${query ? `?${query}` : ""}`, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      // The cookie is httpOnly, so it rides along automatically — but only
      // because this is same-origin, which is the proxy's whole reason to be.
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(
      "Could not reach the console. Check your connection.",
      0,
      "network_error",
    );
  }

  if (response.status === 204) return undefined as T;

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const error = (payload as { error?: { code?: string; message?: string } } | null)
      ?.error;
    throw new ApiError(
      error?.message ?? `Request failed (${response.status}).`,
      response.status,
      error?.code ?? "http_error",
    );
  }
  return payload as T;
}

export const sessionApi = {
  /** Sign in. The token never reaches this code — see app/api/session/route.ts. */
  signIn: (email: string, password: string) =>
    postJson("/api/session/", { email, password }),

  /** Sign out here *and* on the server, so the token stops working. */
  signOut: () => fetch("/api/session/", { method: "DELETE" }),

  /** A one-shot, ~60s credential for the board's socket. */
  wsTicket: () => postJson<{ ticket: string; expires_in_s: number }>("/api/ws-ticket/"),
};

async function postJson<T = unknown>(url: string, body?: unknown): Promise<T> {
  const response = await fetch(url, {
    method: "POST",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const error = (payload as { error?: { code?: string; message?: string } } | null)
      ?.error;
    throw new ApiError(
      error?.message ?? `Request failed (${response.status}).`,
      response.status,
      error?.code ?? "http_error",
    );
  }
  return payload as T;
}
