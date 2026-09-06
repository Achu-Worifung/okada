import Link from "next/link";
import { contactCta } from "@/content/site";

export function ContactCta() {
  return (
    <section
      id="talk"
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
          {contactCta.heading}
        </h2>
        <p
          className="reveal measure mt-6 text-lead text-on-field-secondary"
          style={{ "--i": 1 } as React.CSSProperties}
        >
          {contactCta.lead}
        </p>
        <Link
          href="/contact"
          className="reveal mt-10 inline-flex h-14 items-center rounded-[13px] bg-signal-bright px-6 text-body font-bold text-field transition-transform duration-200 hover:scale-[1.02] active:scale-[0.99]"
          style={{ "--i": 2 } as React.CSSProperties}
        >
          Talk to us
        </Link>
        <p
          className="reveal mt-6 text-small text-on-field-muted"
          style={{ "--i": 3 } as React.CSSProperties}
        >
          {contactCta.note}
        </p>
      </div>
    </section>
  );
}
