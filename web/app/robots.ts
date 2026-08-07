import type { MetadataRoute } from "next";
import { site } from "@/content/site";

// See the note in sitemap.ts — written out at build time, not served live.
export const dynamic = "force-static";

export default function robots(): MetadataRoute.Robots {
  return {
    // `/admin` is the internal operations console — never index or crawl it.
    // (Its page metadata also says noindex; this keeps well-behaved crawlers
    // out of it entirely.)
    rules: { userAgent: "*", allow: "/", disallow: "/admin" },
    sitemap: `${site.url}/sitemap.xml`,
  };
}
