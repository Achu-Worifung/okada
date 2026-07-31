import type { Metadata, Viewport } from "next";
import { Hanken_Grotesk } from "next/font/google";
import { ScrollReveal } from "@/components/scroll-reveal";
import { faq, site } from "@/content/site";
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
};

/**
 * Structured data. The FAQ entries are generated from the same source as the
 * rendered accordion, so the two can never drift apart.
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
      address: {
        "@type": "PostalAddress",
        addressLocality: "Accra",
        addressCountry: "GH",
      },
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
    {
      "@type": "FAQPage",
      mainEntity: faq.items.map((item) => ({
        "@type": "Question",
        name: item.q,
        acceptedAnswer: { "@type": "Answer", text: item.a },
      })),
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
