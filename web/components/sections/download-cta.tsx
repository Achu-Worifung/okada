import { StoreBadges } from "@/components/store-badges";
import { downloadCta } from "@/content/site";

export function DownloadCta() {
  return (
    <section
      id="download"
      className="on-field relative isolate overflow-hidden bg-field text-on-field"
    >
      {/* One green wash rising from the base, echoing the hero's glow. */}
      <div
        className="pointer-events-none absolute inset-x-0 bottom-0 -z-10 h-2/3 opacity-60"
        style={{
          background:
            "radial-gradient(60% 100% at 50% 100%, rgba(61,217,139,0.22), rgba(61,217,139,0) 70%)",
        }}
        aria-hidden="true"
      />

      <div className="page section-y flex flex-col items-center text-center">
        <h2 className="reveal max-w-[16ch] text-h2 text-on-field">
          {downloadCta.heading}
        </h2>
        <p
          className="reveal measure mt-6 text-lead text-on-field-secondary"
          style={{ "--i": 1 } as React.CSSProperties}
        >
          {downloadCta.lead}
        </p>
        <StoreBadges
          variant="light"
          className="reveal mt-10 justify-center"
        />
        <p
          className="reveal mt-6 text-small text-on-field-muted"
          style={{ "--i": 3 } as React.CSSProperties}
        >
          {downloadCta.note}
        </p>
      </div>
    </section>
  );
}
