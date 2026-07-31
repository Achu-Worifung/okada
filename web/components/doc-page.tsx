import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";

/** Shell for the standalone pages (privacy, terms, contact). */
export function DocPage({
  title,
  intro,
  updated,
  children,
}: {
  title: string;
  intro: string;
  updated?: string;
  children: React.ReactNode;
}) {
  return (
    <>
      <SiteHeader overHero={false} />
      <main id="main" className="pt-20">
        <div className="page py-16 lg:py-24">
          <h1 className="max-w-[16ch] text-h2 text-ink">{title}</h1>
          <p className="measure mt-5 text-lead text-secondary">{intro}</p>
          {updated && (
            <p className="mt-6 text-micro font-semibold text-muted">
              Last updated {updated}
            </p>
          )}
          <hr className="mt-10 border-border" />
          <div className="prose-soma mt-10">{children}</div>
        </div>
      </main>
      <SiteFooter />
    </>
  );
}
