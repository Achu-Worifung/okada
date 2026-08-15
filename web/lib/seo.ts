import type { Metadata } from "next";
import { site } from "@/content/site";

/**
 * Page metadata, in one place.
 *
 * The root layout already sets the site-wide Open Graph and Twitter blocks, and
 * Next merges metadata field by field down the tree — but it merges them
 * *whole*. A page that sets only `title` keeps the layout's `openGraph.title`,
 * so every page on the site used to share as "OkadaDrop — Okada package
 * delivery across Accra" no matter which one you posted. The card is what a
 * link looks like in WhatsApp, and WhatsApp is how this site gets passed
 * around, so each page needs its own.
 *
 * Rather than repeat four near-identical strings per page, every page calls
 * this with the three facts that actually differ.
 */
export function pageMetadata({
  title,
  description,
  path,
  index = true,
  follow = true,
}: {
  title: string;
  description: string;
  /** Root-relative, no trailing slash — e.g. "/developers/webhooks". */
  path: string;
  /** False for signed-in tools and transactional pages. */
  index?: boolean;
  follow?: boolean;
}): Metadata {
  // Mirrors the title template in the root layout. The template applies to the
  // <title> tag only; Open Graph takes the string as given, so resolve it here.
  const full = `${title} · ${site.name}`;
  // trailingSlash is on in next.config, so the page really is served at
  // `/track/`. Match it: the canonical, the sitemap entry and the served URL
  // should be one URL, not three that redirect to each other.
  const canonical = `${path}/`;

  return {
    title,
    description,
    alternates: { canonical },
    openGraph: {
      type: "website",
      url: `${site.url}${canonical}`,
      siteName: site.name,
      title: full,
      description,
      locale: "en_GH",
    },
    twitter: { card: "summary_large_image", title: full, description },
    ...(index && follow ? {} : { robots: { index, follow } }),
  };
}
