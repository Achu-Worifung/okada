import type { Metadata, Viewport } from "next";
import { Hanken_Grotesk } from "next/font/google";
import { ScrollReveal } from "@/components/scroll-reveal";
import { footer, site } from "@/content/site";
import "./globals.css";

/**
 * Hanken Grotesk, the app's own family (DESIGN.md §3). One family for the whole
 * site — hierarchy comes from the weight jump (800 → 500), never from a second
 * typeface. Self-hosted and subset by next/font, with metric-matched fallbacks,
 * so there's no layout shift and no runtime request to a font CDN.
 */
const hanken = Hanken_Grotesk({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-hanken",
});

const title = `${site.name} — ${site.tagline}`;

export const metadata: Metadata = {
  metadataBase: new URL(site.url),
  title: { default: title, template: `%s · ${site.name}` },
  description: site.description,
  applicationName: site.name,
  keywords: [
    "okada delivery",
    "package delivery Accra",
    "courier Ghana",
    "send a parcel Accra",
    "motorbike delivery",
    "Mobile Money delivery",
  ],
  alternates: { canonical: "/" },
  openGraph: {
    type: "website",
    url: site.url,
    siteName: site.name,
    title,
    description: site.description,
    locale: "en_GH",
  },
  twitter: {
    card: "summary_large_image",
    title,
    description: site.description,
  },
  robots: {
    index: true,
    follow: true,
    googleBot: { index: true, follow: true, "max-image-preview": "large" },
  },
  category: "technology",
};

export const viewport: Viewport = {
  themeColor: "#0d2317",
  colorScheme: "light",
  // The console's bottom tab bar pads itself with env(safe-area-inset-bottom)
  // so it clears the home indicator. Without `cover` that inset resolves to 0
  // on every device, so the padding was decorative and the bar sat under the
  // indicator. `page` below takes the insets on the sides to match.
  viewportFit: "cover",
};

/**
 * Profile links, for the Organization's `sameAs`.
 *
 * The footer ships placeholder socials until the accounts exist — `x.com/` with
 * no handle, `instagram.com/` with no handle. Handing those to a search engine
 * as "this is us" is a claim about a page that isn't ours, so only links with
 * an actual path survive. Fill in a real handle in content/site.ts and it
 * starts appearing here on its own, with nothing to remember.
 */
const profiles = footer.socials
  .map((social) => social.href)
  .filter((href) => new URL(href).pathname.length > 1);

/**
 * Site-wide structured data.
 *
 * Only what is true on every page belongs here — page-specific types (the FAQ
 * on the homepage, the docs breadcrumbs) are emitted by those pages, because
 * Google requires the markup to describe content actually visible on the page
 * carrying it.
 */
const jsonLd = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "Organization",
      "@id": `${site.url}/#organization`,
      name: site.name,
      url: site.url,
      description: site.description,
      email: site.contactEmail,
      telephone: site.phone,
      // The favicon is the only mark that exists as a file. It is a square SVG
      // of the logo, which is what a logo property is meant to point at.
      logo: `${site.url}/icon.svg`,
      ...(profiles.length > 0 && { sameAs: profiles }),
      address: {
        "@type": "PostalAddress",
        streetAddress: "Osu",
        addressLocality: "Accra",
        addressCountry: "GH",
      },
      contactPoint: [
        {
          "@type": "ContactPoint",
          contactType: "customer support",
          email: site.supportEmail,
          areaServed: "GH",
          availableLanguage: "en",
        },
      ],
    },
    {
      "@type": "WebSite",
      "@id": `${site.url}/#website`,
      name: site.name,
      url: site.url,
      description: site.description,
      publisher: { "@id": `${site.url}/#organization` },
      inLanguage: "en-GH",
    },
    {
      "@type": "MobileApplication",
      name: site.name,
      applicationCategory: "TravelApplication",
      operatingSystem: "iOS, Android",
      description: site.description,
      url: site.url,
      publisher: { "@id": `${site.url}/#organization` },
      offers: {
        "@type": "Offer",
        price: "0",
        priceCurrency: "GHS",
        description: "Free to download. You pay per delivery.",
      },
      areaServed: { "@type": "City", name: "Accra", addressCountry: "GH" },
    },
  ],
};

/**
 * Motion bootstrap. Runs before first paint.
 *
 * The page is fully visible by default; this is the only thing that opts it
 * in to reveal animations, and it does so only when JS is running and the user
 * has not asked for reduced motion. A crawler, a headless renderer or a
 * reduced-motion user therefore always gets the whole page.
 *
 * It deliberately touches nothing React renders — just one attribute on <html>
 * — so hydration stays clean. ScrollReveal takes over after hydration and
 * clears the fallback timer; if it never mounts, the timer strips the opt-in
 * and the page reverts to fully visible.
 */
const revealScript = `(function(){
try{
if(window.matchMedia('(prefers-reduced-motion: reduce)').matches)return;
document.documentElement.setAttribute('data-anim','on');
window.__somaRevealFallback=setTimeout(function(){
  document.documentElement.removeAttribute('data-anim');
},2500);
}catch(e){document.documentElement.removeAttribute('data-anim');}
})();`;

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    // suppressHydrationWarning: revealScript sets data-anim on <html> before
    // React hydrates. That single attribute is the intended difference.
    <html lang="en-GH" className={hanken.variable} suppressHydrationWarning>
      <body className="antialiased">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-40 focus:rounded-button focus:bg-signal focus:px-5 focus:py-3 focus:text-small focus:font-bold focus:text-white"
        >
          Skip to content
        </a>
        {children}
        <ScrollReveal />
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
        />
        <script dangerouslySetInnerHTML={{ __html: revealScript }} />
      </body>
    </html>
  );
}
