import { headers } from "next/headers";
import { API_BASE_URL, envelope } from "@/lib/backend";
import { TENANT_HEADER } from "@/lib/console-headers";

/**
 * Asking for a password-reset link.
 *
 * No cookie is involved — there is nothing to sign in as yet — so this proxy
 * exists only to do what `/api/session` already does for sign-in: attach the
 * fleet slug the middleware resolved from the subdomain, the same way
 * `/fleet/login` needs it. The backend answers identically whether or not the
 * address has an account, and this passes that answer through untouched.
 */
export async function POST(request: Request) {
  let payload: unknown;
  try {
    payload = await request.json();
  } catch {
    return envelope(400, "validation_error", "Send an email address.");
  }

  const slug = (await headers()).get(TENANT_HEADER);
  const outgoing =
    slug && typeof payload === "object" && payload !== null
      ? { ...(payload as Record<string, unknown>), fleet: slug }
      : payload;

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/fleet/password/reset`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(outgoing),
      cache: "no-store",
    });
  } catch {
    return envelope(502, "network_error", "Could not reach the API.");
  }

  const body = await response.json().catch(() => null);
  return Response.json(body ?? {}, { status: response.status });
}
