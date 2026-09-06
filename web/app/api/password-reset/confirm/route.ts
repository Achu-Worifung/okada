import { cookies } from "next/headers";
import { API_BASE_URL, envelope } from "@/lib/backend";
import { SESSION_COOKIE, sessionCookie } from "@/lib/session";

/**
 * Spending a reset link.
 *
 * Confirming needs no fleet slug — like `/verify-email`, the token alone
 * names the account — but unlike that endpoint this one *does* establish a
 * session, so it gets the same treatment `/api/session`'s sign-in does: the
 * backend's `access_token` never reaches the browser, only an httpOnly
 * cookie set from here.
 *
 * The backend already ends every other session this account holds the
 * moment a reset is confirmed. What it cannot see is a *different* account's
 * session sitting in this browser's cookie — someone else signed in here,
 * or a stale tab of the resetting account's own on a shared session model —
 * so, exactly as sign-in does, that gets revoked here too rather than
 * silently overwritten and left live for up to a week.
 */
export async function POST(request: Request) {
  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return envelope(400, "validation_error", "Send a token and a new password.");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/fleet/password/reset/confirm`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
      cache: "no-store",
    });
  } catch {
    return envelope(502, "network_error", "Could not reach the API.");
  }

  const body = await response.json().catch(() => null);
  if (!response.ok) {
    return Response.json(body ?? {}, { status: response.status });
  }

  const token = (body as { access_token?: string } | null)?.access_token;
  if (!token) {
    return envelope(502, "bad_gateway", "The API did not return a session.");
  }

  const store = await cookies();
  const previous = store.get(SESSION_COOKIE)?.value;
  if (previous && previous !== token) {
    try {
      await fetch(`${API_BASE_URL}/fleet/logout`, {
        method: "POST",
        headers: { Authorization: `Bearer ${previous}` },
        cache: "no-store",
      });
    } catch {
      // Best effort, same as sign-out and sign-in: a session we couldn't
      // revoke here still expires on its own within the week.
    }
  }

  store.set(sessionCookie(token));
  // Deliberately not the token — same reason /api/session never returns one.
  return Response.json({ user: (body as { user?: unknown }).user ?? null });
}
