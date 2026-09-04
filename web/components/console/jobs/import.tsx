"use client";

/**
 * Importing a morning's jobs from a spreadsheet.
 *
 * A Ghanaian fleet's dispatch today is a WhatsApp list or a spreadsheet
 * somebody retypes into a phone, and meeting that is worth more than the
 * Partner API — the fleets who need this most are exactly the ones with nobody
 * to write an integration.
 *
 * **Nothing is sent until the dispatcher has seen what will happen.** The file
 * is parsed in the browser first (`lib/csv/jobs.ts`), and every bad row is
 * shown at once, with the row number their own spreadsheet uses. Only a clean
 * file gets a button. The backend then refuses the whole file if any row is
 * bad anyway — the preview is what makes confirming 200 rows reasonable, not
 * what makes it safe.
 *
 * If the server still refuses, its own per-row errors are shown rather than a
 * summary: they arrive in the error envelope's `details.errors`, which is why
 * `ApiError` carries `details` at all.
 */

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Notice } from "@/components/ui";
import { EmptyState, Panel } from "@/components/console/ui";
import { Icon } from "@/components/icons";
import { ApiError, fleetApi, type ImportRowError } from "@/lib/fleet-api";
import {
  MAX_ROWS,
  REQUIRED_COLUMNS,
  parseJobs,
  templateCsv,
  type JobRow,
  type RowError,
} from "@/lib/csv/jobs";

type Checked =
  | { state: "empty" }
  | { state: "ok"; name: string; text: string; rows: JobRow[] }
  | { state: "bad"; name: string; errors: RowError[] };

export function ImportJobs() {
  const router = useRouter();
  const [checked, setChecked] = useState<Checked>({ state: "empty" });
  const [serverErrors, setServerErrors] = useState<ImportRowError[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onFile(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    setError(null);
    setServerErrors([]);
    const text = await file.text();
    const result = parseJobs(text);
    setChecked(
      result.ok
        ? { state: "ok", name: file.name, text, rows: result.rows }
        : { state: "bad", name: file.name, errors: result.errors },
    );
  }

  async function send() {
    if (checked.state !== "ok") return;
    setBusy(true);
    setError(null);
    setServerErrors([]);
    try {
      await fleetApi.importJobs(checked.text);
      router.replace("/console/jobs");
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message);
        const rows = caught.details.errors;
        if (Array.isArray(rows)) setServerErrors(rows as ImportRowError[]);
      } else {
        setError("Couldn't import that file.");
      }
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <Panel
        title="The file"
        description={`A CSV with one job per row, up to ${MAX_ROWS} at a time.`}
        action={
          <a
            href={`data:text/csv;charset=utf-8,${encodeURIComponent(templateCsv())}`}
            download="fleet-jobs-template.csv"
            className="inline-flex items-center gap-1.5 text-small font-bold text-signal hover:underline"
          >
            <Icon name="arrowRight" size={16} strokeWidth={2} />
            Download the template
          </a>
        }
      >
        <label className="flex cursor-pointer flex-col items-center gap-2 rounded-card border border-dashed border-border px-6 py-10 text-center transition-colors hover:bg-soft">
          <Icon name="package" size={24} strokeWidth={1.7} className="text-muted" />
          <span className="text-body font-bold text-ink">
            {checked.state === "empty" ? "Choose a CSV" : checked.name}
          </span>
          <span className="text-micro text-secondary">
            Needs: {REQUIRED_COLUMNS.join(", ")}
          </span>
          <input
            type="file"
            accept=".csv,text/csv"
            className="sr-only"
            onChange={onFile}
          />
        </label>
      </Panel>

      {checked.state === "bad" && (
        <Panel
          title={`${checked.errors.length} ${checked.errors.length === 1 ? "problem" : "problems"} to fix`}
          description="Nothing has been sent. Row numbers match your spreadsheet — the header is row 1."
        >
          <ErrorTable errors={checked.errors} />
        </Panel>
      )}

      {checked.state === "ok" && (
        <Panel
          title={`${checked.rows.length} ${checked.rows.length === 1 ? "job" : "jobs"} ready`}
          description="This is exactly what will be created. Nothing has been sent yet."
        >
          {error && (
            <div className="mb-4">
              <Notice tone="error">{error}</Notice>
            </div>
          )}
          {serverErrors.length > 0 && (
            <div className="mb-4">
              <ErrorTable errors={serverErrors} />
            </div>
          )}

          <div className="-mx-1 overflow-x-auto">
            <table className="w-full min-w-[36rem] text-left text-small">
              <thead>
                <tr className="border-b border-border text-micro uppercase tracking-[0.06em] text-muted">
                  <th className="py-2 pr-3 font-bold">Row</th>
                  <th className="py-2 pr-3 font-bold">Pickup</th>
                  <th className="py-2 pr-3 font-bold">Drop-off</th>
                  <th className="py-2 font-bold">Recipient</th>
                </tr>
              </thead>
              <tbody>
                {checked.rows.map((row, index) => (
                  <tr key={index} className="border-b border-divider">
                    <td className="py-2.5 pr-3 tabular-nums text-muted">
                      {index + 2}
                    </td>
                    <td className="max-w-[14rem] truncate py-2.5 pr-3 text-ink">
                      {row.pickup_address}
                    </td>
                    <td className="max-w-[14rem] truncate py-2.5 pr-3 text-ink">
                      {row.dropoff_address}
                    </td>
                    <td className="py-2.5 text-secondary">
                      {row.recipient_name} · {row.recipient_phone}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="mt-5 flex items-center gap-3">
            <Button busy={busy} onClick={send}>
              Create {checked.rows.length}{" "}
              {checked.rows.length === 1 ? "job" : "jobs"}
            </Button>
            <p className="text-micro text-muted">
              All of them, or none — a file with a bad row imports nothing.
            </p>
          </div>
        </Panel>
      )}

      {checked.state === "empty" && (
        <EmptyState
          icon="package"
          title="Nothing chosen yet"
          body="Pick a file above and we'll check every row before anything is created."
        />
      )}
    </div>
  );
}

function ErrorTable({ errors }: { errors: (RowError | ImportRowError)[] }) {
  return (
    <div className="-mx-1 overflow-x-auto">
      <table className="w-full min-w-[28rem] text-left text-small">
        <thead>
          <tr className="border-b border-border text-micro uppercase tracking-[0.06em] text-muted">
            <th className="py-2 pr-3 font-bold">Row</th>
            <th className="py-2 pr-3 font-bold">Column</th>
            <th className="py-2 font-bold">What is wrong</th>
          </tr>
        </thead>
        <tbody>
          {errors.map((problem, index) => (
            <tr key={index} className="border-b border-divider">
              <td className="py-2.5 pr-3 tabular-nums font-bold text-ink">
                {problem.row}
              </td>
              <td className="py-2.5 pr-3 font-mono text-micro text-secondary">
                {problem.field ?? "—"}
              </td>
              <td className="py-2.5 text-secondary">{problem.message}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
