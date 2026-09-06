import type { Metadata } from "next";
import { footer, site } from "@/content/site";

/**
 * The public site's own identity.
 *
 * This was in the root layout, which every route inherits — so a fleet's
 * console, and worse, the tracking page their customer's customer opens,
 * carried our name forty times in the head: the title template, the
 * description, the Open Graph block, the social profiles and a JSON-LD graph
 * describing our organization.
 *
 * None of it was visible, and all of it was wrong. A white-label product
 * cannot introduce itself to a stranger as us — that is the same defect as the
 * SMS that said "Your OkadaDrop delivery", and fixing only the sentence people
 * read would have been fixing the half that is easy to see.
 *
 * So the root layout is now the shell — fonts, tokens, skip link — and
 * everything that says *who we are* lives here, where only our own public
 * pages inherit it.
 */

const title = `${site.name} — ${site.tagline}`;

export const metadata: Metadata = {
  metadataBase: new URL(site.url),
  title: { default: title, template: `%s · ${site.name}` },
  description: site.description,
  applicationName: site.name,
  keywords: [
    "delivery fleet software Ghana",
    "dispatch software Accra",
    "courier management software",
    "proof of delivery Ghana",
    "last-mile dispatch Ghana",
    "white-label delivery tracking",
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
      "@type": "SoftwareApplication",
      name: site.name,
      applicationCategory: "BusinessApplication",
      applicationSubCategory: "Delivery fleet dispatch and tracking",
      operatingSystem: "Web",
      description: site.description,
      url: site.url,
      publisher: { "@id": `${site.url}/#organization` },
      offers: {
        "@type": "Offer",
        price: "600",
        priceCurrency: "GHS",
        description:
          "Licensed per fleet, billed monthly by bank transfer, VAT inclusive. Four plans by fleet size.",
      },
      areaServed: { "@type": "Country", name: "Ghana" },
    },
  ],
};

export default function MarketingLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <>
      {children}
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
    </>
  );
}
