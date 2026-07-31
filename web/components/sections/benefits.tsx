import { Icon } from "@/components/icons";
import { SectionHeading } from "@/components/section-heading";
import { benefits } from "@/content/site";

/**
 * Benefits.
 *
 * A different world from the sections either side: drenched, argumentative,
 * and carrying a real comparison table rather than another row of cards.
 * Support is never signalled by colour alone — every cell has a glyph and a
 * screen-reader word as well.
 */
export function Benefits() {
  const { comparison } = benefits;

  return (
    <section className="on-field section-y bg-field text-on-field">
      <div className="page grid items-start gap-x-16 gap-y-14 lg:grid-cols-2">
        <div>
          <SectionHeading
            heading={benefits.heading}
            lead={benefits.lead}
            tone="field"
          />

          <ul className="mt-10 flex flex-col gap-7">
            {benefits.points.map((point, i) => (
              <li
                key={point.title}
                className="reveal flex gap-4"
                style={{ "--i": i } as React.CSSProperties}
              >
                <span className="mt-0.5 grid h-7 w-7 flex-none place-items-center rounded-full bg-signal-bright text-field">
                  <Icon name="check" size={15} strokeWidth={3.2} />
                </span>
                <span>
                  <span className="block text-body font-extrabold tracking-[-0.015em] text-on-field">
                    {point.title}
                  </span>
                  <span className="mt-1 block max-w-[42ch] text-body text-on-field-secondary">
                    {point.body}
                  </span>
                </span>
              </li>
            ))}
          </ul>
        </div>

        <div
          className="reveal w-full overflow-x-auto lg:self-center"
          style={{ "--i": 2 } as React.CSSProperties}
        >
          <table className="w-full min-w-[420px] border-collapse text-left">
            <caption className="sr-only">{comparison.caption}</caption>
            <thead>
              <tr>
                <th scope="col" className="w-[42%] pb-4 pr-4">
                  <span className="sr-only">Capability</span>
                </th>
                {comparison.columns.map((col, i) => (
                  <th
                    key={col}
                    scope="col"
                    className={`pb-4 text-center text-small font-extrabold tracking-[-0.01em] ${
                      i === 0 ? "text-signal-bright" : "text-on-field-muted"
                    }`}
                  >
                    {col}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {comparison.rows.map((row) => (
                <tr key={row.label} className="border-t border-field-line">
                  <th
                    scope="row"
                    className="py-4 pr-4 text-small font-semibold text-on-field-secondary"
                  >
                    {row.label}
                  </th>
                  {row.values.map((value, i) => (
                    <td key={comparison.columns[i]} className="py-4 text-center">
                      <span className="inline-flex items-center justify-center">
                        {value ? (
                          <>
                            <Icon
                              name="check"
                              size={19}
                              strokeWidth={3}
                              className={i === 0 ? "text-signal-bright" : "text-on-field-muted"}
                            />
                            <span className="sr-only">Yes</span>
                          </>
                        ) : (
                          <>
                            <span
                              className="block h-0.5 w-4 rounded-full bg-field-line-hi"
                              aria-hidden="true"
                            />
                            <span className="sr-only">No</span>
                          </>
                        )}
                      </span>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
