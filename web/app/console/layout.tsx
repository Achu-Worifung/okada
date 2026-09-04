import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { brandTokens } from "@/lib/branding";
import { API_BASE_URL } from "@/lib/backend";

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

export default async function ConsoleLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const slug = (await headers()).get("x-tenant-slug");
  if (!slug) {
    // Reached only if the middleware did not run or the host named no fleet.
    // Rendering a console with no tenant would be a console showing whatever
    // the API defaults to, which is somebody else's data.
    notFound();
  }

  const branding = await loadBranding(slug);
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

  return (
    <>
      {css && (
        // Safe to interpolate: every value here came out of `brandTokens`,
        // which only ever emits `#rrggbb` it built itself from a parsed
        // colour — a stored string that is not a colour produces no tokens at
        // all rather than reaching this line.
        <style dangerouslySetInnerHTML={{ __html: `:root{${css}}` }} />
      )}
      {children}
    </>
  );
}
