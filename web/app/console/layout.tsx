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

async function loadBranding(slug: string): Promise<Branding | null> {
  try {
    const response = await fetch(
      `${API_BASE_URL}/public/tenants/${encodeURIComponent(slug)}/branding`,
      { cache: "no-store" },
    );
    if (!response.ok) return null;
    return (await response.json()) as Branding;
  } catch {
    // The API being briefly unreachable should not blank the console — the
    // page renders in our own colours, which is a worse brand experience and a
    // much better outage than a white screen.
    return null;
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
  if (branding === null) {
    // An unknown slug and an unreachable API are told apart above; this is the
    // former. A 404 rather than a message, because the set of slugs is the
    // customer list and "no such fleet" must read exactly like "that fleet
    // told us nothing".
    notFound();
  }

  const tokens = brandTokens(branding.primary_color);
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
