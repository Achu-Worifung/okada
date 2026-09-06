import { NextResponse, type NextRequest } from "next/server";
import { tenantFromHostname } from "@/lib/tenant";
import { SESSION_COOKIE } from "@/lib/session";
import { CONSOLE_UNFRAMED_HEADER, TENANT_HEADER } from "@/lib/console-headers";
import {
  CONSOLE_FORGOT_PASSWORD,
  CONSOLE_LOGIN,
  CONSOLE_RESET_PASSWORD,
  consoleRedirect,
} from "@/lib/console-session";
import { isUnder } from "@/lib/paths";

/**
 * Decides, per request, whether this is the marketing site or one fleet's
 * console — and if it is a console, which fleet.
 *
 * The tenant travels on a **request header this middleware sets**, never a
 * query parameter. A header cannot be forged by a link somebody clicks, and
 * the proxy cross-checks it against the tenant the backend resolves from the
 * session, so a mismatch is caught rather than trusted.
 *
 * Our own operations console stays at `/admin` on the apex rather than moving
 * to `admin.<base>`. That is deliberate: as a path it can never collide with a
 * tenant slug, so there is no reserved-name list to keep in sync and no
 * customer called "Admin Couriers" who breaks our console by signing up.
 */

const BASE_DOMAIN = process.env.CONSOLE_BASE_DOMAIN ?? "localhost:3000";

export { TENANT_HEADER };

export function middleware(request: NextRequest) {
  const slug = tenantFromHostname(
    request.headers.get("host"),
    BASE_DOMAIN,
  );

  if (slug === null) {
    // The apex (and anything not under our domain): marketing, /admin, /track.
    // A console URL here has no fleet to be about, so it is not a page.
    if (request.nextUrl.pathname.startsWith("/console")) {
      return NextResponse.rewrite(new URL("/not-found", request.url));
    }
    return NextResponse.next();
  }

  // A tenant subdomain. Everything it serves is the console, so `/` is the
  // board rather than a marketing page a fleet operator has no use for.
  const headers = new Headers(request.headers);
  headers.set(TENANT_HEADER, slug);

  const path = request.nextUrl.pathname;
  // Route handlers keep their own paths. They are the session endpoint and the
  // API proxy, which are not console *pages* — rewriting them under /console
  // sends every proxied call to a route that does not exist, and the console
  // then looks broken in a way that reads like an auth bug rather than a
  // routing one. They still get the tenant header: the proxy cross-checks it.
  if (path.startsWith("/api/")) {
    return NextResponse.next({ request: { headers } });
  }

  // Tracking is public, and on a fleet's own subdomain on purpose — that is
  // where the link in a recipient's text message points, so the address they
  // see reads as the fleet's rather than ours. It is served from `/track`
  // rather than rewritten under `/console` because a recipient is not a
  // console user: they have no session, no account, and no prospect of one.
  // Sending somebody waiting for a parcel to a sign-in form would be the worst
  // possible version of this feature, so this returns before the gate below.
  if (isUnder(path, "/track")) {
    return NextResponse.next({ request: { headers } });
  }

  const url = request.nextUrl.clone();
  if (!path.startsWith("/console")) {
    url.pathname = `/console${path === "/" ? "" : path}`;
  }

  // The sign-in gate. The decision itself lives in `consoleRedirect` and is
  // unit-tested there: it has to reason about `trailingSlash: true`, and
  // getting that wrong once already turned the login page into an infinite
  // redirect to itself.
  const elsewhere = consoleRedirect(url.pathname, {
    signedIn: request.cookies.has(SESSION_COOKIE),
  });
  if (elsewhere !== null) {
    return NextResponse.redirect(new URL(elsewhere, request.url));
  }
  if (
    url.pathname.startsWith(CONSOLE_LOGIN) ||
    url.pathname.startsWith(CONSOLE_FORGOT_PASSWORD) ||
    url.pathname.startsWith(CONSOLE_RESET_PASSWORD)
  ) {
    // The layout renders for every console path and cannot see which one this
    // is, so it is told: these forms are branded but not framed — none of
    // them has an account to show a shell for yet.
    headers.set(CONSOLE_UNFRAMED_HEADER, "1");
  }

  return NextResponse.rewrite(url, { request: { headers } });
}

export const config = {
  // Everything except Next's own assets and the files that must be served from
  // the apex as-is. Route handlers under /api ARE matched: the proxy needs the
  // tenant header too.
  matcher: ["/((?!_next/static|_next/image|favicon.ico|icon.svg|.*\\.png$).*)"],
};
