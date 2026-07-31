import type { MetadataRoute } from "next";
import { site } from "@/content/site";

export default function robots(): MetadataRoute.Robots {
  return {
    // `/admin` is the internal operations console — never index or crawl it.
    // (Its page metadata also says noindex; this keeps well-behaved crawlers
    // out of it entirely.)
    rules: { userAgent: "*", allow: "/", disallow: "/admin" },
    sitemap: `${site.url}/sitemap.xml`,
  };
}
