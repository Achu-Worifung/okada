import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { Benefits } from "@/components/sections/benefits";
import { DownloadCta } from "@/components/sections/download-cta";
import { Faq } from "@/components/sections/faq";
import { Features } from "@/components/sections/features";
import { Hero } from "@/components/sections/hero";
import { HowItWorks } from "@/components/sections/how-it-works";
import { Screenshots } from "@/components/sections/screenshots";
import { Waitlist } from "@/components/sections/waitlist";
import { faq, site } from "@/content/site";

/**
 * FAQ structured data.
 *
 * It lives on this page rather than in the root layout because this is the only
 * page that renders the accordion, and Google requires FAQ markup to describe
 * questions and answers actually visible on the page carrying it — the same
 * block on /terms was describing content that isn't there.
 *
 * The entries come from the same export the accordion renders, so the markup
 * and the page can never drift apart.
 */
const faqJsonLd = {
  "@context": "https://schema.org",
  "@type": "FAQPage",
  "@id": `${site.url}/#faq`,
  isPartOf: { "@id": `${site.url}/#website` },
  mainEntity: faq.items.map((item) => ({
    "@type": "Question",
    name: item.q,
    acceptedAnswer: { "@type": "Answer", text: item.a },
  })),
};

export default function Page() {
  return (
    <>
      <SiteHeader />
      <main id="main">
        <Hero />
        <Features />
        <HowItWorks />
        <Screenshots />
        <Benefits />
        <Waitlist />
        <Faq />
        <DownloadCta />
      </main>
      <SiteFooter />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(faqJsonLd) }}
      />
    </>
  );
}
