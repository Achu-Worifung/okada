"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Button, Notice, Select } from "@/components/ui";
import {
  ConfirmAction,
  Panel,
  RefreshButton,
  relativeTime,
} from "@/components/console/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  adminApi,
  type AdminOverview,
  type AdminRegion,
  type Announcement,
  type AnnouncementTarget,
} from "@/lib/admin-api";

const TITLE_MAX = 120;
const BODY_MAX = 255;

// "senders" is deliberately not offered here: every fleet has exactly one
// sender, its own service account, which runs no app and holds no push
// token. The enum and the backend audience query still support it — old log
// entries can carry it — but there is no one left to compose a new send to.
const TARGETS: { value: AnnouncementTarget; label: string }[] = [
  { value: "riders", label: "All riders" },
  { value: "region", label: "Riders in one region" },
  { value: "all", label: "Everyone in the fleet" },
];

type LoadState = "loading" | "ready" | "failed";

/** Stable per-composed-message id. Retrying the same message reuses it, so a
 *  send that times out can be safely repeated without double-pushing. */
function mintKey(): string {
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    return crypto.randomUUID();
  }
  return `${Date.now()}-${Math.random().toString(36).slice(2)}`;
}

/**
 * Broadcasts: the log first, the composer second.
 *
 * A broadcast can't be recalled, and on a connection that drops mid-request the
 * operator can't tell "never arrived" from "committed, response lost". A blank
 * composer makes the only safe answer (check before resending) impossible, so
 * this opens on what was actually sent. The composer is a button away, and the
 * send itself carries an idempotency key so even a genuine retry can't fan out
 * twice.
 */
export function BroadcastPanel({
  adminKey,
  onAuthError,
  overview,
}: {
  adminKey: string;
  onAuthError: () => void;
  overview: AdminOverview | null;
}) {
  const [log, setLog] = useState<Announcement[]>([]);
  const [logState, setLogState] = useState<LoadState>("loading");
  const [regions, setRegions] = useState<AdminRegion[]>([]);
  const [regionState, setRegionState] = useState<LoadState>("loading");
  const [composing, setComposing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sent, setSent] = useState<string | null>(null);

  const loadLog = useCallback(async () => {
    setBusy(true);
    try {
      setLog(await adminApi.announcements(adminKey));
      setLogState("ready");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setLogState("failed");
    } finally {
      setBusy(false);
    }
  }, [adminKey, onAuthError]);

  const loadRegions = useCallback(async () => {
    setRegionState("loading");
    try {
      setRegions(await adminApi.regions(adminKey));
      setRegionState("ready");
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      // Distinguished from "there are none" — telling an operator to go create
      // a region that already exists sends them to fix the wrong problem.
      setRegionState("failed");
    }
  }, [adminKey, onAuthError]);

  useEffect(() => {
    loadLog();
    loadRegions();
  }, [loadLog, loadRegions]);

  const regionNames = useMemo(
    () => Object.fromEntries(regions.map((r) => [r.id, r.name])),
    [regions],
  );

  return (
    <div className="flex flex-col gap-5">
      {error && <Notice tone="error">{error}</Notice>}
      {sent && <Notice tone="success">{sent}</Notice>}

      <Panel
        title="Broadcasts"
        description="Announcements sent to this fleet's riders — each one lands in the recipient's in-app inbox and on their phone when push is configured. Nothing here can be recalled."
        action={
          <div className="flex items-center gap-2">
            <RefreshButton
              onRefresh={loadLog}
              busy={busy}
              label="Refresh the broadcast log"
            />
            <Button
              variant={composing ? "secondary" : "primary"}
              onClick={() => {
                setComposing((c) => !c);
                setSent(null);
                setError(null);
              }}
              aria-expanded={composing}
              className="!h-11 !px-4"
            >
              {composing ? "Cancel" : "New broadcast"}
            </Button>
          </div>
        }
      >
        {composing && (
          <Composer
            adminKey={adminKey}
            regions={regions}
            regionState={regionState}
            onRetryRegions={loadRegions}
            overview={overview}
            onAuthError={onAuthError}
            onError={setError}
            onSent={(message) => {
              setSent(message);
              setComposing(false);
              loadLog();
            }}
          />
        )}

        <BroadcastLog
          entries={log}
          state={logState}
          regionNames={regionNames}
          onRetry={loadLog}
          onCompose={() => setComposing(true)}
        />
      </Panel>
    </div>
  );
}

/* ------------------------------------------------------------------ log --- */

function targetLabel(
  entry: Pick<Announcement, "target" | "region_id">,
  regionNames: Record<string, string>,
): string {
  if (entry.target === "region") {
    return entry.region_id
      ? (regionNames[entry.region_id] ?? "One region")
      : "A since-deleted region";
  }
  return {
    all: "Everyone",
    senders: "All senders",
    riders: "All riders",
    region: "One region",
  }[entry.target];
}

function BroadcastLog({
  entries,
  state,
  regionNames,
  onRetry,
  onCompose,
}: {
  entries: Announcement[];
  state: LoadState;
  regionNames: Record<string, string>;
  onRetry: () => void;
  onCompose: () => void;
}) {
  if (state === "loading") {
    return (
      <p className="py-10 text-center text-small text-muted" role="status">
        Loading the log…
      </p>
    );
  }

  if (state === "failed") {
    return (
      <div className="rounded-card border border-dashed border-border px-6 py-10 text-center">
        <p className="text-body font-extrabold text-ink">
          Couldn&rsquo;t load the log
        </p>
        <p className="measure mx-auto mt-1.5 text-small text-secondary">
          Past sends are hidden until this loads. Don&rsquo;t resend anything
          until you can see what already went out.
        </p>
        <button
          type="button"
          onClick={onRetry}
          className="mt-4 inline-flex h-11 items-center rounded-button border border-border px-4 text-small font-bold text-ink transition-colors hover:border-signal"
        >
          Try again
        </button>
      </div>
    );
  }

  if (entries.length === 0) {
    return (
      <div className="rounded-card border border-dashed border-border px-6 py-12 text-center">
        <Icon name="signal" size={26} strokeWidth={1.6} className="mx-auto text-muted" />
        <p className="mt-3 text-body font-extrabold text-ink">
          No broadcasts sent yet
        </p>
        <p className="measure mx-auto mt-1.5 text-small text-secondary">
          Announcements you send appear here with who they reached, so you can
          always check before sending something twice.
        </p>
        <button
          type="button"
          onClick={onCompose}
          className="mt-4 inline-flex h-11 items-center gap-1.5 rounded-button bg-signal px-4 text-small font-bold text-white transition-colors hover:bg-[#00693c]"
        >
          <Icon name="plus" size={15} strokeWidth={2.4} />
          Write the first one
        </button>
      </div>
    );
  }

  return (
    <ol className="flex flex-col gap-2.5">
      {entries.map((entry) => (
        <li
          key={entry.id}
          className="rounded-card border border-border bg-surface p-4"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <p className="min-w-0 flex-1 truncate text-small font-extrabold text-ink">
              {entry.title}
            </p>
            <span className="flex-none text-micro text-muted">
              {relativeTime(entry.created_at)}
            </span>
          </div>
          <p className="measure mt-1 text-small text-secondary">{entry.body}</p>
          <div className="mt-2.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-micro">
            <span className="rounded-full bg-soft px-2 py-0.5 font-bold text-slate">
              {targetLabel(entry, regionNames)}
            </span>
            <span className="text-muted">
              reached{" "}
              <strong className="font-bold text-ink">
                {entry.recipient_count.toLocaleString()}
              </strong>{" "}
              {entry.recipient_count === 1 ? "person" : "people"}
            </span>
          </div>
        </li>
      ))}
    </ol>
  );
}

/* ------------------------------------------------------------- composer --- */

function Composer({
  adminKey,
  regions,
  regionState,
  onRetryRegions,
  overview,
  onAuthError,
  onError,
  onSent,
}: {
  adminKey: string;
  regions: AdminRegion[];
  regionState: LoadState;
  onRetryRegions: () => void;
  overview: AdminOverview | null;
  onAuthError: () => void;
  onError: (message: string | null) => void;
  onSent: (message: string) => void;
}) {
  // Riders first: the narrower audience is the safer default, and it's the one
  // an ops team actually sends to most.
  const [target, setTarget] = useState<AnnouncementTarget>("riders");
  const [regionId, setRegionId] = useState("");
  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [reach, setReach] = useState<number | null>(null);
  const [armed, setArmed] = useState(false);
  const [busy, setBusy] = useState(false);

  // One key per composed message: held across retries of this message, minted
  // fresh only once a send lands.
  const keyRef = useRef(mintKey());

  useEffect(() => {
    if (!regionId && regions.length > 0) setRegionId(regions[0].id);
  }, [regions, regionId]);

  const needsRegion = target === "region";

  /** An instant, approximate reach from the polled overview, so there's always
   *  a number on screen even before the exact count lands on a slow link. */
  const estimate = useMemo(() => {
    if (!overview) return null;
    if (target === "all") return overview.total_users;
    if (target === "senders") return overview.total_senders;
    if (target === "riders") return overview.total_riders;
    return regions.find((r) => r.id === regionId)?.rider_count ?? null;
  }, [overview, target, regions, regionId]);

  // Exact count, straight from the same query the send will run.
  useEffect(() => {
    if (needsRegion && !regionId) return;
    let cancelled = false;
    setReach(null);
    adminApi
      .audienceSize(adminKey, { target, region_id: needsRegion ? regionId : null })
      .then((result) => {
        if (!cancelled) setReach(result.recipients);
      })
      .catch(() => {
        // The estimate stands in; the confirm still names a number.
      });
    return () => {
      cancelled = true;
    };
  }, [adminKey, target, regionId, needsRegion]);

  // Any edit invalidates an armed confirm — the number on the button must
  // always describe the message actually about to go out.
  useEffect(() => {
    setArmed(false);
  }, [target, regionId, title, body]);

  const shown = reach ?? estimate;
  const people =
    shown === null
      ? "this audience"
      : `${shown.toLocaleString()} ${shown === 1 ? "person" : "people"}`;

  const ready =
    title.trim().length > 0 &&
    body.trim().length > 0 &&
    (!needsRegion || regionId !== "");

  async function send() {
    setBusy(true);
    onError(null);
    try {
      const result = await adminApi.broadcast(adminKey, {
        title: title.trim(),
        body: body.trim(),
        target,
        region_id: needsRegion ? regionId : null,
        idempotency_key: keyRef.current,
      });
      keyRef.current = mintKey();
      onSent(
        result.replayed
          ? `Already sent — this message had gone out to ${result.recipient_count.toLocaleString()} ${result.recipient_count === 1 ? "person" : "people"}. Nothing was sent twice.`
          : result.recipient_count === 0
            ? "Nobody matched that audience, so nothing was sent."
            : `Sent to ${result.recipient_count.toLocaleString()} ${result.recipient_count === 1 ? "person" : "people"}.`,
      );
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      onError(
        caught instanceof ApiError && caught.code === "network_error"
          ? "The connection dropped before we heard back, so this may or may not have sent. Press send again — it carries a one-time key, so it can't go out twice."
          : caught instanceof ApiError
            ? caught.message
            : "Could not send the broadcast.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="mb-6 flex flex-col gap-5 rounded-card border border-dashed border-border bg-soft/40 p-4 sm:p-5"
      onSubmit={(event) => {
        event.preventDefault();
        if (ready) setArmed(true);
      }}
    >
      <Select
        label="Audience"
        value={target}
        options={TARGETS}
        onChange={setTarget}
        hint={shown === null ? undefined : `Reaches ${people} right now.`}
      />

      {needsRegion &&
        (regionState === "loading" ? (
          <p className="text-small text-secondary" role="status">
            Loading regions…
          </p>
        ) : regionState === "failed" ? (
          <p className="flex flex-wrap items-center gap-2 text-small text-secondary">
            Couldn&rsquo;t load the region list.
            <button
              type="button"
              onClick={onRetryRegions}
              className="font-bold text-signal underline underline-offset-2 hover:text-tint-ink"
            >
              Try again
            </button>
          </p>
        ) : regions.length === 0 ? (
          <p className="text-small text-secondary">
            No regions exist yet — add one under Regions first.
          </p>
        ) : (
          <Select
            label="Region"
            value={regionId}
            options={regions.map((r) => ({
              value: r.id,
              label: `${r.name} · ${r.rider_count} riders`,
            }))}
            onChange={setRegionId}
          />
        ))}

      <div>
        <label htmlFor="broadcast-title" className="block text-small font-bold text-ink">
          Title
        </label>
        <input
          id="broadcast-title"
          type="text"
          value={title}
          maxLength={TITLE_MAX}
          placeholder="Hourly pay is live"
          onChange={(e) => setTitle(e.target.value)}
          aria-describedby="broadcast-title-count"
          className="mt-2 h-12 w-full rounded-field border border-border bg-surface px-4 text-body text-ink placeholder:text-muted focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
        />
        <Counter id="broadcast-title-count" length={title.length} max={TITLE_MAX} />
      </div>

      <div>
        <label htmlFor="broadcast-body" className="block text-small font-bold text-ink">
          Message
        </label>
        <textarea
          id="broadcast-body"
          value={body}
          rows={3}
          maxLength={BODY_MAX}
          placeholder="Clock a shift in the app and earn by the hour on top of your deliveries."
          onChange={(e) => setBody(e.target.value)}
          aria-describedby="broadcast-body-count"
          className="mt-2 w-full resize-y rounded-field border border-border bg-surface p-4 text-body text-ink placeholder:text-muted focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
        />
        <Counter id="broadcast-body-count" length={body.length} max={BODY_MAX} />
      </div>

      {(title.trim() || body.trim()) && (
        <div>
          <p className="text-small font-bold text-ink">Preview</p>
          <div className="mt-2 flex items-start gap-3 rounded-card border border-border bg-surface p-4">
            <span className="grid h-9 w-9 flex-none place-items-center rounded-[10px] bg-tint text-tint-ink">
              <Icon name="bike" size={18} strokeWidth={2.2} aria-hidden="true" />
            </span>
            <div className="min-w-0">
              <p className="truncate text-small font-extrabold text-ink">
                {title.trim() || "Title"}
              </p>
              {/* Two lines, because that's what a phone actually shows — a
                  preview that reads fully and lands truncated is a lie. */}
              <p className="mt-0.5 line-clamp-2 text-small text-secondary">
                {body.trim() || "Message"}
              </p>
            </div>
          </div>
          <p className="mt-1.5 text-micro text-muted">
            Phones cut the message off after about two lines.
          </p>
        </div>
      )}

      <ConfirmAction
        label="Review and send"
        confirmLabel={`Yes, send to ${people}`}
        consequence={
          <>
            This goes to {people} and can&rsquo;t be recalled. Everyone gets an
            inbox entry, and a push if they have notifications on.
          </>
        }
        busy={busy}
        disabled={!ready}
        armed={armed}
        onArmedChange={setArmed}
        onConfirm={send}
      />
    </form>
  );
}

function Counter({
  id,
  length,
  max,
}: {
  id: string;
  length: number;
  max: number;
}) {
  const full = length >= max;
  return (
    <p
      id={id}
      aria-live="polite"
      className={`mt-1.5 text-right text-micro ${full ? "font-bold text-[#8a5e13]" : "text-muted"}`}
    >
      {full ? `${max}/${max} — no more room` : `${length}/${max}`}
    </p>
  );
}
