import { Icon } from "@/components/icons";
import type { Endpoint } from "@/content/developers";

/**
 * The repeated shapes in the API docs: an endpoint row, a field table and a
 * callout. All server-rendered — nothing here needs to run in the browser.
 */

const METHOD_TONE: Record<Endpoint["method"], string> = {
  GET: "bg-soft text-slate",
  POST: "bg-tint text-tint-ink",
  PUT: "bg-soft text-slate",
  DELETE: "bg-[#fdecec] text-[#a3211e]", // 5.9:1 — the danger hue, quieted
};

/** The HTTP verb, as a fixed-width chip so a column of them stays aligned. */
export function Method({ method }: { method: Endpoint["method"] }) {
  return (
    <span
      className={`inline-flex h-6 w-[4.25rem] flex-none items-center justify-center rounded-md text-[0.6875rem] font-extrabold tracking-[0.04em] ${METHOD_TONE[method]}`}
    >
      {method}
    </span>
  );
}

export function EndpointList({
  endpoints,
}: {
  endpoints: readonly Endpoint[];
}) {
  return (
    <ul className="not-prose divide-y divide-divider border-y border-border">
      {endpoints.map((endpoint) => (
        <li key={`${endpoint.method} ${endpoint.path}`} className="py-4">
          <div className="flex items-center gap-3">
            <Method method={endpoint.method} />
            <code className="min-w-0 break-all font-mono text-small font-semibold text-ink">
              {endpoint.path}
            </code>
          </div>
          <p className="mt-2 text-body text-secondary">{endpoint.summary}</p>
          {endpoint.detail && (
            <p className="measure mt-1.5 text-small text-muted">
              {endpoint.detail}
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}

export type Column = { key: string; header: string; mono?: boolean };

/**
 * A reference table that becomes a stack of labelled cards under `sm`, rather
 * than a table scrolled sideways — a field name you can't see is a field you
 * can't use.
 */
export function RefTable({
  columns,
  rows,
  caption,
}: {
  columns: readonly Column[];
  rows: readonly Record<string, React.ReactNode>[];
  caption: string;
}) {
  return (
    <div className="not-prose">
      <table className="w-full border-collapse text-left">
        <caption className="sr-only">{caption}</caption>
        <thead className="hidden sm:table-header-group">
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className="border-b border-border pb-2.5 pr-5 text-micro font-extrabold uppercase tracking-[0.06em] text-muted last:pr-0"
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="block sm:table-row-group">
          {rows.map((row, i) => (
            <tr
              key={i}
              className="block border-b border-divider py-4 last:border-0 sm:table-row sm:py-0"
            >
              {columns.map((column, ci) => (
                <td
                  key={column.key}
                  className={`block pr-5 last:pr-0 sm:table-cell sm:border-b sm:border-divider sm:py-3.5 sm:align-top ${
                    ci === 0
                      ? "text-body font-semibold text-ink"
                      : "mt-1 text-small text-secondary sm:mt-0"
                  } ${column.mono ? "font-mono text-small" : ""}`}
                >
                  {/* The header, repeated inline, is what makes the stacked
                      layout readable once the real <thead> is hidden. */}
                  {ci > 0 && (
                    <span className="mr-2 text-micro font-bold uppercase tracking-[0.05em] text-muted sm:hidden">
                      {column.header}
                    </span>
                  )}
                  {row[column.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** A single aside the reader must not skim past. */
export function Callout({
  tone = "note",
  title,
  children,
}: {
  tone?: "note" | "warn";
  title: string;
  children: React.ReactNode;
}) {
  const warn = tone === "warn";
  return (
    <aside
      className={`not-prose rounded-card border  ${
        warn ? "border-[#f3d4d3] bg-[#fdf3f2]" : "border-tint-border bg-tint"
      }`}
    >
      <div className="p-5">
        <p
          className={`flex items-center gap-2 text-small font-extrabold ${
            warn ? "text-[#a3211e]" : "text-tint-ink"
          }`}
        >
          <Icon name={warn ? "alert" : "check"} size={17} strokeWidth={2.2} />
          {title}
        </p>
        <div
          className={`mt-2 text-small leading-[1.65] ${
            warn ? "text-[#7d3230]" : "text-tint-ink"
          }`}
        >
          {children}
        </div>
      </div>
    </aside>
  );
}
