/**
 * The console's session cookie.
 *
 * The browser holds an opaque token it cannot read and JavaScript cannot
 * reach. That is the whole point of Slice 5's session design finally paying
 * off: a token in `localStorage` is one XSS away from being stolen and, being
 * a 30-day JWT, could not be revoked once it was.
 *
 * The `__Host-` prefix is not decoration. A browser refuses to store a cookie
 * with that prefix unless it is `Secure`, has `Path=/`, and carries **no
 * `Domain` attribute** — which means the cookie is locked to exactly the host
 * that set it. One fleet's console therefore cannot read another's cookie, and
 * neither can the apex, and that is enforced by the browser rather than by us
 * remembering to scope something correctly.
 */

/** Requires HTTPS, which `localhost` is not — so the prefix is dropped there. */
const SECURE = process.env.NODE_ENV === "production";

export const SESSION_COOKIE = SECURE ? "__Host-fleet_session" : "fleet_session";

/** Matches the backend's SESSION_TTL (7 days) so the two expire together. */
const MAX_AGE_S = 7 * 24 * 60 * 60;

export function sessionCookie(token: string) {
  return {
    name: SESSION_COOKIE,
    value: token,
    httpOnly: true,
    secure: SECURE,
    // Lax rather than Strict: a fleet operator following a link from their
    // email to the console should arrive signed in. Lax still withholds the
    // cookie from cross-site POSTs, which is the case that matters.
    sameSite: "lax" as const,
    path: "/",
    maxAge: MAX_AGE_S,
  };
}

/** The same cookie, expired — what DELETE sets to clear it. */
export function clearedCookie() {
  return { ...sessionCookie(""), maxAge: 0 };
}
