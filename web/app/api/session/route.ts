import { cookies, headers } from "next/headers";
import { API_BASE_URL, envelope } from "@/lib/backend";
import { TENANT_HEADER } from "@/lib/console-headers";
import { clearedCookie, SESSION_COOKIE, sessionCookie } from "@/lib/session";

/**
 * Signing in and out.
 *
 * The only two places a session token is ever handled, and it never reaches the
 * browser: `POST` exchanges credentials for a token and puts it straight into
 * an httpOnly cookie, so the page that triggered the sign-in cannot read what
 * it just obtained.
 */

export async function POST(request: Request) {
  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return envelope(400, "validation_error", "Send an email and a password.");
  }

  // Which fleet's console this sign-in came from. The middleware resolves it
  // from the subdomain and sets it on the request; the backend needs it to look
  // the account up in the right tenant, because `/fleet/login` has no session
  // yet to resolve one from. Absent on the apex, where sign-in is the founding
  // tenant — so it is only ever added, never required.
  const slug = (await headers()).get(TENANT_HEADER);
  const outgoing =
    slug && typeof payload === "object" && payload !== null
      ? { ...(payload as Record<string, unknown>), fleet: slug }
      : payload;

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/fleet/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(outgoing),
      cache: "no-store",
    });
  } catch {
    return envelope(502, "network_error", "Could not reach the API.");
  }

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    // The backend's envelope, verbatim. A rewritten message here would mean
    // "wrong password" and "your account is not verified" arriving as the same
    // sentence.
    return Response.json(body ?? {}, { status: response.status });
  }

  const token = (body as { access_token?: string } | null)?.access_token;
  if (!token) {
    return envelope(502, "bad_gateway", "The API did not return a session.");
  }

  const store = await cookies();

  // This browser can arrive here already holding a live session — a re-auth,
  // a second sign-in after the tab sat idle, someone new at a shared machine.
  // That old session is about to be overwritten below regardless, so end it
  // on the backend too rather than leaving it live for up to a week: otherwise
  // the Team page's session list shows the same browser twice, one row nobody
  // can explain. Only after the *new* login has succeeded — a failed sign-in
  // attempt must never cost someone their still-good session.
  const previous = store.get(SESSION_COOKIE)?.value;
  if (previous && previous !== token) {
    try {
      await fetch(`${API_BASE_URL}/fleet/logout`, {
        method: "POST",
        headers: { Authorization: `Bearer ${previous}` },
        cache: "no-store",
      });
    } catch {
      // Best effort, same as sign-out below: a session we couldn't revoke
      // here still expires on its own within the week.
    }
  }

  store.set(sessionCookie(token));
  // Deliberately not the token: the client gets who it signed in as, and
  // nothing it could replay. That is the entire reason this route exists.
  return Response.json({ user: (body as { user?: unknown }).user ?? null });
}

export async function DELETE() {
  const store = await cookies();
  const token = store.get(SESSION_COOKIE)?.value;

  if (token) {
    // Revoke first, clear second. The other order leaves a live token behind
    // whenever the second step fails — the browser looks signed out while the
    // credential still works, which is the failure this endpoint exists to
    // prevent.
    try {
      await fetch(`${API_BASE_URL}/fleet/logout`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
        cache: "no-store",
      });
    } catch {
      // Best effort. A cookie we cannot revoke is still a cookie worth
      // clearing, and the session expires on its own within the week.
    }
  }

  store.set(clearedCookie());
  return new Response(null, { status: 204 });
}
