"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { Icon } from "@/components/icons";
import { TrackingMap } from "@/components/tracking/live-map";
import type { IconName } from "@/components/icons";
import {
  ApiError,
  normalizeTrackingInput,
  trackingApi,
  type DeliveryStatus,
  type PublicTracking,
} from "@/lib/api";

/* The five states of a delivery in the order they happen. The two terminal
   failure states (cancelled, expired) sit outside this line — they replace the
   stepper with a notice rather than filling a step. */
const STEPS: {
  status: Exclude<DeliveryStatus, "cancelled" | "expired">;
  label: string;
  detail: string;
  icon: IconName;
}[] = [
  { status: "pending", label: "Finding a rider", detail: "Matching a nearby okada.", icon: "search" },
  { status: "accepted", label: "Rider on the way", detail: "Heading to the pickup point.", icon: "bike" },
  { status: "picked_up", label: "Picked up", detail: "The package is with the rider.", icon: "package" },
  { status: "in_transit", label: "In transit", detail: "On the way to the drop-off.", icon: "route" },
  { status: "delivered", label: "Delivered", detail: "Handed over at the door.", icon: "check" },
];

const STEP_INDEX: Record<DeliveryStatus, number> = {
  pending: 0,
  accepted: 1,
  picked_up: 2,
  in_transit: 3,
  delivered: 4,
  cancelled: -1,
  expired: -1,
};

/** Human copy for a status, used in the timeline and the hero. */
function statusCopy(status: DeliveryStatus): { label: string; detail: string; icon: IconName } {
  switch (status) {
    case "cancelled":
      return { label: "Cancelled", detail: "This delivery was cancelled.", icon: "x" };
    case "expired":
      return { label: "No rider found", detail: "We couldn't find a rider in time.", icon: "alert" };
    default:
      return STEPS[STEP_INDEX[status]];
  }
}

const TERMINAL: DeliveryStatus[] = ["delivered", "cancelled", "expired"];
const PACKAGE_LABEL = { small: "Small package", medium: "Medium package", large: "Large package" };

function timeAgo(iso: string): string {
  const secs = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (secs < 45) return "just now";
  const mins = Math.round(secs / 60);
  if (mins < 60) return `${mins} min${mins === 1 ? "" : "s"} ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours} hour${hours === 1 ? "" : "s"} ago`;
  const days = Math.round(hours / 24);
  return `${days} day${days === 1 ? "" : "s"} ago`;
}

function clockTime(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

/** An ETA in minutes rendered as a clock time — "4:35 PM". */
function arrivalClock(etaMin: number): string {
  return new Date(Date.now() + etaMin * 60_000).toLocaleTimeString([], {
    hour: "numeric",
    minute: "2-digit",
  });
}

/** A compact "arrives ~4:35 PM · about 12 min" label. */
function etaLabel(etaMin: number): string {
  const mins =
    etaMin < 60
      ? `about ${etaMin} min`
      : `about ${Math.floor(etaMin / 60)} hr ${etaMin % 60} min`;
  return `~${arrivalClock(etaMin)} · ${mins}`;
}

export function TrackView({
  initialReference = "",
  initialData = null,
}: {
  /** Seeded from `/track/{reference}`, where the recipient's link lands. */
  initialReference?: string;
  /** Fetched on the server for that route, so the first paint is the delivery
   *  rather than a spinner — and the fleet's colours are already on it. */
  initialData?: PublicTracking | null;
} = {}) {
  const router = useRouter();
  const params = useSearchParams();
  // The path wins over the query: `/track/{id}` is the link people are sent,
  // and `?id=` is the older shape kept working for links already in phones.
  const idFromUrl = initialReference || params.get("id") || "";

  const [input, setInput] = useState(idFromUrl);
  const [current, setCurrent] = useState<string | null>(idFromUrl || null);
  const [data, setData] = useState<PublicTracking | null>(initialData);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [fetchedAt, setFetchedAt] = useState<number | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(async (id: string, background = false) => {
    if (!background) {
      setLoading(true);
      setError(null);
    }
    try {
      const result = await trackingApi.get(id);
      setData(result);
      setError(null);
      setFetchedAt(Date.now());
    } catch (e) {
      const message =
        e instanceof ApiError
          ? e.status === 404
            ? "We couldn't find a delivery with that tracking reference. Check it and try again."
            : e.message
          : "Something went wrong. Please try again.";
      if (!background) {
        setData(null);
        setError(message);
      }
    } finally {
      if (!background) setLoading(false);
    }
  }, []);

  // Load whenever the active reference changes.
  useEffect(() => {
    if (current) void load(current);
  }, [current, load]);

  // Poll for updates while the delivery is still moving. Stops once terminal.
  // A rider reporting a live position is polled harder: that response moves the
  // dot on the map, and twelve seconds of lag reads as a stuck rider.
  useEffect(() => {
    if (pollRef.current) clearInterval(pollRef.current);
    if (!current || !data || TERMINAL.includes(data.status)) return;
    const every = data.rider?.lat != null ? 6_000 : 12_000;
    pollRef.current = setInterval(() => void load(current, true), every);
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, [current, data, load]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const id = normalizeTrackingInput(input);
    if (!id) return;
    setCurrent(id);
    // Keep the URL shareable and refresh-safe without a full navigation.
    router.replace(`/track/${encodeURIComponent(id)}/`, { scroll: false });
  };

  return (
    <div className="mx-auto max-w-[720px]">
      <LookupForm
        value={input}
        onChange={setInput}
        onSubmit={submit}
        loading={loading}
      />

      {error && <ErrorCard message={error} />}

      {loading && !data && <Skeleton />}

      {data && (
        <TrackingResult
          data={data}
          fetchedAt={fetchedAt}
          onRefresh={() => current && load(current)}
        />
      )}
    </div>
  );
}

function LookupForm({
  value,
  onChange,
  onSubmit,
  loading,
}: {
  value: string;
  onChange: (v: string) => void;
  onSubmit: (e: React.FormEvent) => void;
  loading: boolean;
}) {
  return (
    <form onSubmit={onSubmit} className="flex flex-col gap-3 sm:flex-row">
      <label className="sr-only" htmlFor="tracking-ref">
        Tracking reference
      </label>
      <div className="relative flex-1">
        <span className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-muted">
          <Icon name="search" size={20} />
        </span>
        <input
          id="tracking-ref"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Paste your tracking reference or link"
          autoComplete="off"
          spellCheck={false}
          className="h-14 w-full rounded-field border border-border bg-surface pl-12 pr-4 text-body text-ink outline-none transition-colors placeholder:text-muted focus:border-signal"
        />
      </div>
      <button
        type="submit"
        disabled={loading}
        className="inline-flex h-14 items-center justify-center rounded-button bg-signal px-7 text-body font-bold text-white transition-[transform,background-color] duration-200 ease-[var(--ease-out-quart)] hover:bg-[#00693c] active:scale-[0.98] disabled:opacity-60"
      >
        {loading ? "Tracking…" : "Track"}
      </button>
    </form>
  );
}

function ErrorCard({ message }: { message: string }) {
  return (
    <div className="mt-6 flex items-start gap-3 rounded-card border border-[#f0cfce] bg-[#fdf3f2] p-4 text-small font-medium text-[#a3211e]">
      <span className="mt-0.5 flex-none">
        <Icon name="alert" size={18} />
      </span>
      <p>{message}</p>
    </div>
  );
}

function TrackingResult({
  data,
  fetchedAt,
  onRefresh,
}: {
  data: PublicTracking;
  fetchedAt: number | null;
  onRefresh: () => void;
}) {
  const copy = statusCopy(data.status);
  const failed = data.status === "cancelled" || data.status === "expired";
  // Re-render the "updated Ns ago" label on a slow tick without refetching.
  const [, force] = useState(0);
  useEffect(() => {
    const t = setInterval(() => force((n) => n + 1), 30_000);
    return () => clearInterval(t);
  }, []);

  return (
    <div className="mt-8">
      {/* Hero: reference + current state */}
      <div
        className={`rounded-card border p-6 ${
          failed
            ? "border-[#f0cfce] bg-[#fdf3f2]"
            : data.status === "delivered"
              ? "border-tint-border bg-tint"
              : "border-border bg-soft"
        }`}
      >
        <div className="flex items-center justify-between gap-4">
          <span className="text-micro font-semibold uppercase tracking-[0.14em] text-muted">
            {data.reference}
          </span>
          {!TERMINAL.includes(data.status) && (
            <button
              type="button"
              onClick={onRefresh}
              className="inline-flex items-center gap-1.5 rounded-full border border-border bg-surface px-3 py-1.5 text-micro font-semibold text-secondary transition-colors hover:text-ink"
            >
              <Icon name="refresh" size={14} />
              Refresh
            </button>
          )}
        </div>

        <div className="mt-4 flex items-center gap-4">
          <span
            className={`grid h-14 w-14 flex-none place-items-center rounded-field ${
              failed
                ? "bg-[#f7dedd] text-[#a3211e]"
                : "bg-signal text-white"
            }`}
          >
            <Icon name={copy.icon} size={26} strokeWidth={2} />
          </span>
          <div className="min-w-0">
            <h2 className="text-h3 text-ink">{copy.label}</h2>
            <p className="mt-0.5 text-small text-secondary">{copy.detail}</p>
          </div>
        </div>

        {/* A single-drop delivery shows its one arrival estimate here. A
            multi-drop trip shows a per-recipient estimate on each drop row
            instead — a shared number would be wrong for every drop but the
            last. */}
        {data.eta_min != null && data.stops.length === 0 && !failed && (
          <div className="mt-4 inline-flex items-center gap-2 rounded-full bg-surface px-3.5 py-1.5 text-small font-semibold text-ink">
            <span className="text-signal">
              <Icon name="clock" size={15} />
            </span>
            Arrives {etaLabel(data.eta_min)}
          </div>
        )}

        {fetchedAt && !TERMINAL.includes(data.status) && (
          <p className="mt-4 text-micro text-muted">
            Live — updated {timeAgo(new Date(fetchedAt).toISOString())}. This page
            refreshes on its own.
          </p>
        )}
      </div>

      {/* The map is an enhancement: with no map SDK configured this renders
          nothing and the page is the stepper-and-timeline view it has always
          been. Withheld for a cancelled or expired delivery — there is no
          journey left to draw. */}
      {!failed && <TrackingMap data={data} />}

      {/* Progress stepper (hidden for the failure states) */}
      {!failed && <Stepper status={data.status} />}

      {/* Route */}
      <RouteCard data={data} />

      {/* Rider */}
      {data.rider && <RiderCard rider={data.rider} />}

      {/* Multi-drop stops */}
      {data.stops.length > 0 && <StopsCard data={data} />}

      {/* Timeline */}
      <Timeline data={data} />
    </div>
  );
}

function Stepper({ status }: { status: DeliveryStatus }) {
  const activeIndex = STEP_INDEX[status];
  return (
    <ol className="mt-8">
      {STEPS.map((step, i) => {
        const done = i < activeIndex;
        const active = i === activeIndex;
        const last = i === STEPS.length - 1;
        return (
          <li key={step.status} className="flex gap-4">
            {/* Rail: dot + connector */}
            <div className="flex flex-col items-center">
              <span
                className={`grid h-9 w-9 flex-none place-items-center rounded-full border-2 transition-colors ${
                  done
                    ? "border-signal bg-signal text-white"
                    : active
                      ? "border-signal bg-tint text-signal"
                      : "border-border bg-surface text-muted"
                }`}
              >
                {done ? (
                  <Icon name="check" size={16} strokeWidth={2.4} />
                ) : (
                  <Icon name={step.icon} size={16} strokeWidth={2} />
                )}
              </span>
              {!last && (
                <span
                  className={`w-0.5 flex-1 ${i < activeIndex ? "bg-signal" : "bg-border"}`}
                  style={{ minHeight: 28 }}
                />
              )}
            </div>
            {/* Copy */}
            <div className={`pb-6 ${active ? "" : ""}`}>
              <p
                className={`text-body font-bold ${
                  done || active ? "text-ink" : "text-muted"
                }`}
              >
                {step.label}
                {active && (
                  <span className="ml-2 inline-flex items-center rounded-full bg-signal px-2 py-0.5 align-middle text-[0.65rem] font-bold uppercase tracking-wide text-white">
                    Now
                  </span>
                )}
              </p>
              <p className="mt-0.5 text-small text-secondary">{step.detail}</p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

function Card({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="mt-4 rounded-card border border-border bg-surface p-5">
      <h3 className="text-micro font-semibold uppercase tracking-[0.12em] text-muted">
        {title}
      </h3>
      <div className="mt-3">{children}</div>
    </section>
  );
}

function RouteCard({ data }: { data: PublicTracking }) {
  return (
    <Card title="Route">
      <div className="flex gap-4">
        <div className="flex flex-col items-center pt-1.5">
          <span className="h-3 w-3 rounded-full border-2 border-ink bg-surface" />
          <span className="my-1 w-0.5 flex-1 bg-border" style={{ minHeight: 24 }} />
          <span className="text-ink">
            <Icon name="pin" size={16} strokeWidth={2} />
          </span>
        </div>
        <div className="flex-1 space-y-4">
          <div>
            <p className="text-micro font-semibold text-muted">Pickup</p>
            <p className="text-body text-ink">{data.pickup_address}</p>
          </div>
          <div>
            <p className="text-micro font-semibold text-muted">
              Drop-off · {data.recipient_name}
            </p>
            <p className="text-body text-ink">{data.dropoff_address}</p>
          </div>
        </div>
      </div>
      <p className="mt-4 border-t border-divider pt-3 text-small text-secondary">
        {PACKAGE_LABEL[data.package_size]}
      </p>
    </Card>
  );
}

function RiderCard({ rider }: { rider: NonNullable<PublicTracking["rider"]> }) {
  const initial = (rider.name?.trim()[0] ?? "R").toUpperCase();
  return (
    <Card title="Your rider">
      <div className="flex items-center gap-4">
        <span className="grid h-12 w-12 flex-none place-items-center rounded-full bg-tint text-lead font-bold text-tint-ink">
          {initial}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-body font-bold text-ink">
            {rider.name ?? "Your rider"}
          </p>
          {rider.vehicle && (
            <p className="text-small text-secondary">{rider.vehicle}</p>
          )}
        </div>
        {rider.rating != null && (
          <span className="inline-flex items-center gap-1 rounded-full bg-soft px-3 py-1.5 text-small font-bold text-ink">
            <span className="text-signal">
              <Icon name="star" size={15} />
            </span>
            {rider.rating.toFixed(1)}
          </span>
        )}
      </div>
    </Card>
  );
}

function StopsCard({ data }: { data: PublicTracking }) {
  const rows = [
    ...data.stops.map((s) => ({
      key: String(s.sequence),
      name: s.recipient_name,
      address: s.dropoff_address,
      delivered: s.status === "delivered",
      active: s.status === "in_transit",
      etaMin: s.eta_min,
      final: false,
    })),
    {
      key: "final",
      name: data.recipient_name,
      address: data.dropoff_address,
      delivered: data.status === "delivered",
      active:
        data.status === "in_transit" &&
        data.stops.every((s) => s.status === "delivered"),
      etaMin: data.eta_min,
      final: true,
    },
  ];
  return (
    <Card title={`Drop-offs (${rows.length})`}>
      <ul className="space-y-3">
        {rows.map((r, i) => (
          <li key={r.key} className="flex items-center gap-3">
            <span
              className={`grid h-6 w-6 flex-none place-items-center rounded-full text-micro font-bold ${
                r.delivered
                  ? "bg-signal text-white"
                  : r.active
                    ? "border-2 border-signal bg-tint text-signal"
                    : "bg-soft text-muted"
              }`}
            >
              {r.delivered ? <Icon name="check" size={13} strokeWidth={2.4} /> : i + 1}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-small font-semibold text-ink">
                {r.name}
                {r.final && (
                  <span className="ml-1.5 text-micro font-medium text-muted">
                    · Final drop
                  </span>
                )}
              </p>
              <p className="truncate text-micro text-muted">{r.address}</p>
            </div>
            {!r.delivered && (r.etaMin != null || r.active) && (
              <div className="flex-none text-right">
                {r.etaMin != null && (
                  <p className="text-small font-bold text-ink">
                    ~{arrivalClock(r.etaMin)}
                  </p>
                )}
                {r.active && (
                  <p className="text-micro font-bold text-signal">On the way</p>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Timeline({ data }: { data: PublicTracking }) {
  // Latest first — the freshest update reads at the top.
  const events = [...data.events].reverse();
  return (
    <Card title="Timeline">
      <ol className="space-y-4">
        {events.map((event, i) => {
          const copy = statusCopy(event.status);
          const isLatest = i === 0;
          return (
            <li key={`${event.status}-${event.created_at}-${i}`} className="flex gap-3">
              <span
                className={`mt-1 h-2.5 w-2.5 flex-none rounded-full ${
                  isLatest ? "bg-signal ring-4 ring-tint" : "bg-border"
                }`}
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline justify-between gap-3">
                  <p className="text-body font-semibold text-ink">{copy.label}</p>
                  <time className="flex-none text-micro text-muted" dateTime={event.created_at}>
                    {clockTime(event.created_at)}
                  </time>
                </div>
                {event.note && (
                  <p className="mt-0.5 text-small text-secondary">{event.note}</p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </Card>
  );
}

function Skeleton() {
  return (
    <div className="mt-8 animate-pulse space-y-4" aria-hidden="true">
      <div className="h-32 rounded-card bg-soft" />
      <div className="h-56 rounded-card bg-soft" />
      <div className="h-32 rounded-card bg-soft" />
    </div>
  );
}
