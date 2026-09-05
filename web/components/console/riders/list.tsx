"use client";

/**
 * The fleet's roster, and what each rider has earned.
 *
 * Two things sit on one page because a fleet operator does one job with them:
 * pay people. The roster answers "who works here and can they ride"; the
 * earnings report answers "what do I owe them this week". Splitting those
 * across two routes would mean cross-referencing by hand.
 *
 * **Nothing here moves money.** `payouts` was deleted in Slice 1 — Paystack
 * transfers out of our own balance were the single most licence-triggering
 * thing in the repo — and this replaced it. It is the fleet's own wage ledger:
 * a total, a CSV their accountant can open, and a "paid" mark the fleet sets
 * itself.
 */

import { usePathname, useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { Button, Notice, Field } from "@/components/ui";
import {
  ConfirmAction,
  EmptyState,
  Pager,
  Panel,
  SearchInput,
  StatCard,
  VerificationPill,
  money,
  relativeTime,
} from "@/components/console/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  fleetApi,
  type EarningsReport,
  type RiderPage,
} from "@/lib/fleet-api";
import { onSessionLost } from "@/lib/console-session";
import { useLiveQuery, POLL_ELSEWHERE } from "@/lib/live/use-live-query";
import type { VerificationStatus } from "@/lib/admin-api";

const PAGE = 20;

/** Today and a week back, which is how a Ghanaian fleet pays. */
function defaultWindow(): { from: string; to: string } {
  const today = new Date();
  const week = new Date(today);
  week.setDate(week.getDate() - 6);
  const iso = (d: Date) => d.toISOString().slice(0, 10);
  return { from: iso(week), to: iso(today) };
}

export function RidersView() {
  const router = useRouter();
  const pathname = usePathname();
  const [query, setQuery] = useState("");
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const fetcher = useCallback(
    () => fleetApi.riders({ q: query || undefined, limit: PAGE, offset }),
    [query, offset],
  );
  const polled = useLiveQuery<RiderPage>({
    fetcher,
    intervals: { foreground: POLL_ELSEWHERE },
    errorMessage: "Couldn't load your riders just now.",
    onAuthError: onSessionLost(router.replace, pathname),
  });

  const riders = polled.data?.items ?? [];
  const online = riders.filter((r) => r.is_online).length;

  return (
    <div className="space-y-6">
      <div className="grid gap-3 sm:grid-cols-3">
        <StatCard icon="users" label="On the roster" value={polled.data?.total ?? "—"} />
        <StatCard
          icon="signal"
          label="Online now"
          value={online}
          tone={online > 0 ? "signal" : "neutral"}
        />
        <StatCard
          icon="alert"
          label="Suspended"
          value={riders.filter((r) => r.is_banned).length}
          tone={riders.some((r) => r.is_banned) ? "warn" : "neutral"}
        />
      </div>

      {error && <Notice tone="error">{error}</Notice>}
      {polled.error && <Notice tone="error">{polled.error}</Notice>}

      <Panel
        title="Riders"
        description="Everyone who rides for you, and whether they can work today."
        action={
          <SearchInput
            value={query}
            onChange={(value) => {
              setQuery(value);
              setOffset(0);
            }}
            placeholder="Name or phone"
          />
        }
      >
        {riders.length === 0 && !polled.loading ? (
          <EmptyState
            icon="bike"
            title={query ? "Nobody matches" : "No riders yet"}
            body={
              query
                ? "Try a different name or number."
                : "Riders appear here once they sign in to your app with your fleet code."
            }
          />
        ) : (
          <ul className="divide-y divide-border">
            {riders.map((rider) => (
              <li
                key={rider.user_id}
                className="flex flex-wrap items-center justify-between gap-3 py-3"
              >
                <div className="min-w-0">
                  <p className="flex items-center gap-2 truncate text-small font-bold text-ink">
                    {rider.is_online && (
                      <span
                        className="h-2 w-2 flex-none rounded-full bg-signal"
                        aria-label="Online"
                      />
                    )}
                    {rider.name ?? "Unnamed rider"}
                  </p>
                  <p className="truncate text-micro text-muted">
                    {rider.phone} · {rider.vehicle ?? "No vehicle recorded"} ·
                    joined {relativeTime(rider.joined_at)}
                  </p>
                </div>
                <div className="flex items-center gap-3">
                  <VerificationPill
                    status={rider.verification_status as VerificationStatus}
                  />
                  <BanControl
                    userId={rider.user_id}
                    banned={rider.is_banned}
                    onDone={polled.refresh}
                    onError={setError}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
        {polled.data && (
          <Pager
            offset={offset}
            limit={PAGE}
            total={polled.data.total}
            onOffset={setOffset}
          />
        )}
      </Panel>

      <EarningsPanel />
    </div>
  );
}

function BanControl({
  userId,
  banned,
  onDone,
  onError,
}: {
  userId: string;
  banned: boolean;
  onDone: () => void;
  onError: (message: string | null) => void;
}) {
  const [armed, setArmed] = useState(false);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    onError(null);
    try {
      await action();
      setArmed(false);
      onDone();
    } catch (caught) {
      onError(caught instanceof ApiError ? caught.message : "That didn't work.");
    } finally {
      setBusy(false);
    }
  }

  if (banned) {
    return (
      <Button
        variant="secondary"
        busy={busy}
        onClick={() => run(() => fleetApi.unbanRider(userId))}
      >
        Let them work again
      </Button>
    );
  }
  return (
    <ConfirmAction
      label="Suspend"
      confirmLabel="Yes, suspend them"
      tone="danger"
      // Scoped to this fleet, and the copy says so: the same person may ride
      // for somebody else, and that is not the fleet's to end.
      consequence="They stop being offered work by your fleet. It does not affect any other fleet they ride for, and you can undo it here."
      busy={busy}
      armed={armed}
      onArmedChange={setArmed}
      onConfirm={() => run(() => fleetApi.banRider(userId, "Suspended from the console"))}
    />
  );
}

function EarningsPanel() {
  const [range, setRange] = useState(defaultWindow());
  const [report, setReport] = useState<EarningsReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  async function load() {
    setBusy("load");
    setError(null);
    try {
      setReport(await fleetApi.earnings(range.from, range.to));
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Couldn't work that out.",
      );
    } finally {
      setBusy(null);
    }
  }

  async function markPaid(userId: string) {
    setBusy(userId);
    setError(null);
    try {
      await fleetApi.markPaid(userId, range.from, range.to);
      await load();
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Couldn't mark that paid.",
      );
    } finally {
      setBusy(null);
    }
  }

  return (
    <Panel
      title="Earnings"
      description="What your riders earned in a window, and what you have not settled yet. No money moves through us — this is your own ledger."
      action={
        // The CSV goes through the proxy like everything else, so the cookie
        // rides along and no token is ever put in a URL.
        <a
          href={`/api/fleet/riders/earnings/?from=${range.from}&to=${range.to}&format=csv`}
          className="inline-flex items-center gap-1.5 text-small font-bold text-signal hover:underline"
        >
          <Icon name="arrowRight" size={16} strokeWidth={2} />
          Download CSV
        </a>
      }
    >
      <div className="flex flex-wrap items-end gap-3">
        <Field
          label="From"
          type="text"
          value={range.from}
          onChange={(from) => setRange((r) => ({ ...r, from }))}
        />
        <Field
          label="To"
          type="text"
          value={range.to}
          onChange={(to) => setRange((r) => ({ ...r, to }))}
        />
        <Button busy={busy === "load"} onClick={load}>
          Work it out
        </Button>
      </div>

      {error && (
        <div className="mt-4">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      {report && (
        <>
          <div className="mt-5 flex flex-wrap gap-6">
            <Total label="Earned in this window" value={report.total_earnings} />
            <Total label="Not yet marked paid" value={report.total_unpaid} />
          </div>
          <div className="-mx-1 mt-4 overflow-x-auto">
            <table className="w-full min-w-[34rem] text-left text-small">
              <thead>
                <tr className="border-b border-border text-micro uppercase tracking-[0.06em] text-muted">
                  <th className="py-2 pr-3 font-bold">Rider</th>
                  <th className="py-2 pr-3 font-bold">Shifts</th>
                  <th className="py-2 pr-3 font-bold">Hours</th>
                  <th className="py-2 pr-3 font-bold">Jobs</th>
                  <th className="py-2 pr-3 font-bold">Earned</th>
                  <th className="py-2 font-bold">Unpaid</th>
                </tr>
              </thead>
              <tbody>
                {report.riders.map((row) => (
                  <tr key={row.user_id} className="border-b border-divider">
                    <td className="py-2.5 pr-3 text-ink">
                      {row.name ?? "Unnamed rider"}
                      <span className="block text-micro text-muted">{row.phone}</span>
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums text-secondary">{row.shifts}</td>
                    <td className="py-2.5 pr-3 tabular-nums text-secondary">
                      {row.hours.toFixed(1)}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums text-secondary">
                      {row.deliveries}
                    </td>
                    <td className="py-2.5 pr-3 tabular-nums font-bold text-ink">
                      {money(row.shift_earnings)}
                    </td>
                    <td className="py-2.5">
                      {row.unpaid_earnings > 0 ? (
                        <Button
                          variant="secondary"
                          busy={busy === row.user_id}
                          onClick={() => markPaid(row.user_id)}
                        >
                          Mark {money(row.unpaid_earnings)} paid
                        </Button>
                      ) : (
                        <span className="text-micro text-muted">Settled</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {report.riders.length === 0 && (
            <p className="mt-4 text-small text-secondary">
              Nobody worked a shift in that window.
            </p>
          )}
        </>
      )}
    </Panel>
  );
}

function Total({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <p className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
        {label}
      </p>
      <p className="mt-1 text-title font-extrabold text-ink">{money(value)}</p>
    </div>
  );
}
