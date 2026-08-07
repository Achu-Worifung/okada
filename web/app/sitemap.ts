import type { MetadataRoute } from "next";
import { docsNav } from "@/content/developers";
import { site } from "@/content/site";

// Emitted as a file at build time rather than served by a running route. The
// site is a static export, so there is no server to generate this per request —
// and nothing here needs one: the URL list is derived entirely from checked-in
// content.
export const dynamic = "force-static";

export default function sitemap(): MetadataRoute.Sitemap {
  const now = new Date();
  return [
    { url: site.url, lastModified: now, changeFrequency: "monthly", priority: 1 },
    // The docs track the API, so they change more often than the rest of the
    // site. docsNav is reading pages only, so this needs no exclusion — the
    // dashboard lives in docsConsole precisely because it is a signed-in
    // surface with nothing to index, and its metadata says noindex to match.
    ...docsNav.map((item) => ({
      url: `${site.url}${item.href}`,
      lastModified: now,
      changeFrequency: "monthly" as const,
      priority: item.href === "/developers" ? 0.8 : 0.6,
    })),
    { url: `${site.url}/track`, lastModified: now, changeFrequency: "monthly", priority: 0.7 },
    { url: `${site.url}/privacy`, lastModified: now, changeFrequency: "yearly", priority: 0.3 },
    { url: `${site.url}/terms`, lastModified: now, changeFrequency: "yearly", priority: 0.3 },
    { url: `${site.url}/contact`, lastModified: now, changeFrequency: "yearly", priority: 0.5 },
  ];
}
