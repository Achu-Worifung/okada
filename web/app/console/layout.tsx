import { cookies, headers } from "next/headers";
import { notFound } from "next/navigation";
import { ConsoleShell } from "@/components/console/shell";
import { brandTokens } from "@/lib/branding";
import { API_BASE_URL } from "@/lib/backend";
import { CONSOLE_UNFRAMED_HEADER } from "@/lib/console-headers";
import { SESSION_COOKIE } from "@/lib/session";

/**
 * The console shell, rendered on the server so a fleet's brand is in the first
 * byte of HTML.
 *
 * That timing is the whole reason this is a server component. Fetching the
 * branding from the browser would paint our green first and the customer's
 * colours a moment later — a flash of the wrong brand on every page load,
 * which is exactly what a white-label product cannot do.
 */

export const dynamic = "force-dynamic";

type Branding = {
  slug: string;
  display_name: string;
  logo_url: string | null;
  primary_color: string | null;
  support_phone: string | null;
};

/**
 * Three outcomes, not two, and the difference is the whole point:
 *
 * * the branding — paint the fleet's colours;
 * * `"unknown"` — the API answered and has no such fleet, so this host names
 *   nobody and the console must 404;
 * * `"unreachable"` — the API said nothing. **Not a 404.** A dispatcher whose
 *   backend blinks must not be told their fleet does not exist; they get the
 *   console in our own colours, which is a worse brand moment and a far better
 *   outage than a "not found" page on the screen they work from all day.
 *
 * Collapsing the last two is what made an API blip look like a deleted tenant.
 */
type BrandingResult = Branding | "unknown" | "unreachable";

async function loadBranding(slug: string): Promise<BrandingResult> {
  let response: Response;
  try {
    response = await fetch(
      `${API_BASE_URL}/public/tenants/${encodeURIComponent(slug)}/branding`,
      { cache: "no-store" },
    );
  } catch {
    return "unreachable";
  }
  // A 404 is the API telling us there is no such fleet — the only status that
  // means the slug is wrong. Everything else (500, 502, a gateway timeout) is
  // the API having a bad moment, and says nothing about whether the fleet
  // exists.
  if (response.status === 404) return "unknown";
  if (!response.ok) return "unreachable";
  try {
    return (await response.json()) as Branding;
  } catch {
    return "unreachable";
  }
}

/**
 * Who is signed in, resolved on the server.
 *
 * The shell used to ask for this after hydration, which meant an owner saw a
 * three-item nav and then a six-item one — Billing and Team appearing a beat
 * late, on the screen where they are most likely to be looked for. The cookie
 * is readable here, so the answer can be in the first byte, for the same
 * reason the fleet's colours are.
 *
 * A failure is not a sign-out: the middleware has already checked the cookie
 * exists, and the surfaces below turn a real 401 into a redirect through
 * `onSessionLost`. Returning null here just means the nav shows what everyone
 * can see, which is the safe direction.
 */
async function loadAccount(
  token: string | undefined,
): Promise<{ email: string; role: string } | null> {
  if (!token) return null;
  try {
    const response = await fetch(`${API_BASE_URL}/fleet/me`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
    });
    if (!response.ok) return null;
    const account = (await response.json()) as { email: string; role: string };
    return { email: account.email, role: account.role };
  } catch {
    return null;
  }
}

export default async function ConsoleLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const requestHeaders = await headers();
  const slug = requestHeaders.get("x-tenant-slug");
  // Set by the middleware, which is the only place that still knows the
  // request's own path — a layout is rendered for many of them.
  const signedOut = requestHeaders.get(CONSOLE_UNFRAMED_HEADER) === "1";
  if (!slug) {
    // Reached only if the middleware did not run or the host named no fleet.
    // Rendering a console with no tenant would be a console showing whatever
    // the API defaults to, which is somebody else's data.
    notFound();
  }

  const [branding, account] = await Promise.all([
    loadBranding(slug),
    loadAccount((await cookies()).get(SESSION_COOKIE)?.value),
  ]);
  if (branding === "unknown") {
    // A 404 rather than a message, because the set of slugs is the customer
    // list and "no such fleet" must read exactly like "that fleet told us
    // nothing".
    notFound();
  }

  // Unbranded rather than absent while the API is down: `brandTokens` emits
  // nothing for a colour it cannot parse, and the console falls back to our
  // own palette, which is exactly the behaviour wanted here.
  const tokens =
    branding === "unreachable" ? {} : brandTokens(branding.primary_color);
  const css = Object.entries(tokens)
    .map(([name, value]) => `${name}:${value}`)
    .join(";");

  // The fleet's own name, or the slug while the API is down — never ours. A
  // white-labelled console showing "OkadaDrop" during an outage would be the
  // one moment a customer's customer learns whose software this is.
  const fleetName = branding === "unreachable" ? slug : branding.display_name;

  return (
    <>
      {css && (
        // Safe to interpolate: every value here came out of `brandTokens`,
        // which only ever emits `#rrggbb` it built itself from a parsed
        // colour — a stored string that is not a colour produces no tokens at
        // all rather than reaching this line.
        <style dangerouslySetInnerHTML={{ __html: `:root{${css}}` }} />
      )}
      {/* The login page is branded but not framed: a shell with an account
          menu and a nav, shown to somebody who is not signed in, offers two
          destinations that will bounce them straight back here. */}
      {signedOut ? (
        children
      ) : (
        <ConsoleShell
          fleetName={fleetName}
          email={account?.email ?? ""}
          role={account?.role ?? null}
        >
          {children}
        </ConsoleShell>
      )}
    </>
  );
}
