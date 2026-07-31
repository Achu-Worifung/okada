/**
 * Section heading.
 *
 * Deliberately just a heading and a lead — no tracked uppercase eyebrow above
 * every section. One cadence for the whole page.
 */
export function SectionHeading({
  heading,
  lead,
  tone = "light",
  align = "start",
  className = "",
}: {
  heading: string;
  lead?: string;
  tone?: "light" | "field";
  align?: "start" | "center";
  className?: string;
}) {
  const field = tone === "field";
  return (
    <div
      className={`${align === "center" ? "mx-auto text-center" : ""} ${className}`}
    >
      <h2
        className={`reveal max-w-[19ch] text-h2 ${field ? "text-on-field" : "text-ink"} ${
          align === "center" ? "mx-auto" : ""
        }`}
      >
        {heading}
      </h2>
      {lead && (
        <p
          className={`reveal measure mt-5 text-lead ${field ? "text-on-field-secondary" : "text-secondary"} ${
            align === "center" ? "mx-auto" : ""
          }`}
          style={{ "--i": 1 } as React.CSSProperties}
        >
          {lead}
        </p>
      )}
    </div>
  );
}
