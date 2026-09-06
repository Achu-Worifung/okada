/**
 * What a dead session means, in one place.
 *
 * Every polling surface in the console takes an `onAuthError`, and each one
 * deciding for itself would give a dispatcher three different experiences of
 * the same event: one screen redirecting, one showing an error, one quietly
 * retrying against a token that will never work again.
 *
 * There are two ways to arrive here and they are not the same thing:
 *
 * * **The cookie is gone.** The middleware catches that before a page renders
 *   and sends the browser to the login form. Cheap and flicker-free.
 * * **The cookie is there and the session behind it is not** — revoked from
 *   the Team page, expired, or the fleet user removed. Nothing but a request
 *   can discover that, so a 401 from any poll lands here.
 *
 * The second is the case the whole opaque-session design exists for (§4.2):
 * a JWT could not be revoked before its expiry, and a row can. This function
 * is where that becomes something a person actually sees.
 */

import { samePath } from "@/lib/paths";

/** Where a signed-out console goes. The middleware uses the same path. */
export const CONSOLE_LOGIN = "/console/login";

/** Asking for a reset link — reachable with no session, same as login. */
export const CONSOLE_FORGOT_PASSWORD = "/console/forgot-password";

/**
 * Spending one — also reachable with no session, and deliberately *not*
 * bounced away from a signed-in browser either (unlike the other two): the
 * link was mailed for a reason, and the account it names may not be the one
 * a stale cookie on this browser happens to belong to. See `consoleRedirect`.
 */
export const CONSOLE_RESET_PASSWORD = "/console/reset-password";

/** Where a signed-in console lands when it has nowhere more specific to go. */
export const CONSOLE_HOME = "/console/board";

/**
 * Where a console request should go instead, or null to let it through.
 *
 * The cookie-presence check behind `signedIn` is deliberately the *cheap*
 * gate and not the real one: a cookie says nothing about whether the session
 * behind it is still live — revoked from the Team page, expired, or belonging
 * to a dispatcher since removed from the fleet. Only a request discovers that,
 * and `onSessionLost` is where it lands. What this saves is the worse of the
 * two experiences: a signed-out dispatcher watching a console paint and then
 * vanish, which reads as "your data is gone".
 */
export function consoleRedirect(
  pathname: string,
  { signedIn }: { signedIn: boolean },
): string | null {
  const atLogin = samePath(pathname, CONSOLE_LOGIN);
  const atForgotPassword = samePath(pathname, CONSOLE_FORGOT_PASSWORD);
  const atResetPassword = samePath(pathname, CONSOLE_RESET_PASSWORD);
  if (signedIn) {
    // Reset alone is let through either way — see its own constant above.
    if (atResetPassword) return null;
    return atLogin || atForgotPassword ? CONSOLE_HOME : null;
  }
  if (atLogin || atForgotPassword || atResetPassword) return null;
  // `/console` and `/console/board` are both just "the console" — sending
  // somebody back to where they already default to is a query string that
  // says nothing.
  const worthRemembering =
    !samePath(pathname, CONSOLE_HOME) && !samePath(pathname, "/console");
  return worthRemembering
    ? `${CONSOLE_LOGIN}?next=${encodeURIComponent(pathname)}`
    : CONSOLE_LOGIN;
}

/**
 * Build the `onAuthError` for a console surface.
 *
 * `replace`, never `push`: the page the session died on is not somewhere the
 * back button should return to, because going back would 401 again.
 */
export function onSessionLost(
  replace: (href: string) => void,
  pathname?: string,
): () => void {
  return () => {
    const next =
      pathname && pathname !== CONSOLE_LOGIN
        ? `?next=${encodeURIComponent(pathname)}`
        : "";
    replace(`${CONSOLE_LOGIN}${next}`);
  };
}

/**
 * Where to go after signing in.
 *
 * Only same-origin absolute paths are honoured. A `next` arrives in a URL
 * anyone can hand a dispatcher, so `//evil.example` or `https://evil.example`
 * — both of which a browser resolves as *other origins* — must not survive
 * this, or the login form becomes an open redirect on a page people are
 * trained to type a password into.
 */
export function safeNext(next: string | null): string {
  if (!next) return CONSOLE_HOME;
  if (!next.startsWith("/") || next.startsWith("//")) return CONSOLE_HOME;
  return next;
}
