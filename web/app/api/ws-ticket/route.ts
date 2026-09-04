import { cookies } from "next/headers";
import { API_BASE_URL, envelope } from "@/lib/backend";
import { SESSION_COOKIE } from "@/lib/session";

/**
 * Trades the session cookie for a one-shot socket ticket.
 *
 * A WebSocket cannot carry an `Authorization` header, so its credential ends
 * up in the URL — and a URL lands in browser history, proxy logs and the
 * `Referer` of anything the page opens next. Putting a seven-day session token
 * there would undo the reason the session is a cookie at all.
 *
 * So the page spends the cookie here, over HTTPS, for a ticket that lives a
 * minute and works once (see app/modules/fleet/ws_tickets.py). A ticket found
 * in a log afterwards is already dead.
 */
export async function POST() {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) {
    return envelope(401, "unauthorized", "Sign in to continue.");
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/fleet/ws-ticket`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
  } catch {
    return envelope(502, "network_error", "Could not reach the API.");
  }

  const body = await response.text();
  return new Response(body || null, {
    status: response.status,
    headers: { "content-type": "application/json", "cache-control": "no-store" },
  });
}
