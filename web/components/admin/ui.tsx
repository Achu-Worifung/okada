"use client";

import { Fragment, useCallback, useId, useRef, useState } from "react";
import { Button } from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import type { IconName } from "@/content/site";
import type {
  DeliveryStatus,
  VerificationStatus,
} from "@/lib/admin-api";

/** Admin-console primitives, layered on the shared OkadaDrop tokens. The developer
 *  dashboard's Button/Field/Notice are reused directly; these add the
 *  operations-view chrome (stat cards, tabs, chips, tables). */

export function StatCard({
  icon,
  label,
  value,
  sub,
  tone = "neutral",
}: {
  icon: IconName;
  label: string;
  value: string | number;
  sub?: string;
  tone?: "neutral" | "signal" | "warn";
}) {
  const accent = {
    neutral: "text-slate",
    signal: "text-signal",
    warn: "text-[#a3211e]",
  }[tone];
  return (
    <div className="rounded-card border border-border bg-surface p-5">
      <div className="flex items-center justify-between">
        <p className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
          {label}
        </p>
        <Icon name={icon} size={18} strokeWidth={2} className={accent} />
      </div>
      {/* The same role as the seller dashboard's stat tile, so the same step:
          a figure, not a heading. Tracking comes with it. */}
      <p className="mt-3 text-title font-extrabold text-ink">{value}</p>
      {sub && <p className="mt-1 text-micro text-secondary">{sub}</p>}
    </div>
  );
}

/** The status-language of the whole console: one colour per delivery state. */
const DELIVERY_TONE: Record<
  DeliveryStatus,
  { dot: string; text: string; bg: string }
> = {
  pending: { dot: "bg-[#c8871b]", text: "text-[#8a5e13]", bg: "bg-[#fbf1de]" },
  accepted: { dot: "bg-signal", text: "text-tint-ink", bg: "bg-tint" },
  picked_up: { dot: "bg-signal", text: "text-tint-ink", bg: "bg-tint" },
  in_transit: { dot: "bg-signal", text: "text-tint-ink", bg: "bg-tint" },
  delivered: { dot: "bg-slate", text: "text-slate", bg: "bg-soft" },
  cancelled: { dot: "bg-[#c0605d]", text: "text-[#a3211e]", bg: "bg-[#fdf3f2]" },
  expired: { dot: "bg-[#c0605d]", text: "text-[#a3211e]", bg: "bg-[#fdf3f2]" },
};

const ACTIVE: DeliveryStatus[] = ["accepted", "picked_up", "in_transit"];

export function DeliveryStatusPill({ status }: { status: DeliveryStatus }) {
  const tone = DELIVERY_TONE[status] ?? DELIVERY_TONE.pending;
  const live = ACTIVE.includes(status);
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-micro font-bold ${tone.bg} ${tone.text}`}
    >
      <span
        aria-hidden="true"
        className={`h-1.5 w-1.5 rounded-full ${tone.dot} ${live ? "animate-pulse" : ""}`}
      />
      {status.replace(/_/g, " ")}
    </span>
  );
}

const VERIFY_TONE: Record<
  VerificationStatus,
  { text: string; bg: string; label: string }
> = {
  approved: { text: "text-tint-ink", bg: "bg-tint", label: "Approved" },
  pending: { text: "text-[#8a5e13]", bg: "bg-[#fbf1de]", label: "Awaiting review" },
  action_needed: {
    text: "text-[#a3211e]",
    bg: "bg-[#fdf3f2]",
    label: "Action needed",
  },
  incomplete: { text: "text-slate", bg: "bg-soft", label: "Incomplete" },
};

export function VerificationPill({ status }: { status: VerificationStatus }) {
  const tone = VERIFY_TONE[status] ?? VERIFY_TONE.incomplete;
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-1 text-micro font-bold ${tone.bg} ${tone.text}`}
    >
      {tone.label}
    </span>
  );
}

export type TabSpec<T extends string> = {
  id: T;
  label: string;
  icon: IconName;
  badge?: number;
  /** Read aloud in place of the bare numeral ("3" tells a screen reader nothing). */
  badgeLabel?: string;
  /** Starts a new group in the bar — reading tabs vs. tabs that change things. */
  startsGroup?: boolean;
};

/** Stable ids so tab and panel can point at each other. */
export const tabButtonId = (id: string) => `admin-tab-${id}`;
export const tabPanelId = (id: string) => `admin-panel-${id}`;

/**
 * A pill-group tab bar implementing the full ARIA tab pattern.
 *
 * The half-version (role + aria-selected, no `aria-controls`, no roving
 * tabindex) is worse than plain buttons: it promises a screen reader an
 * interaction model that isn't there. Arrow/Home/End move between tabs, only
 * the active tab is in the tab order, and each button names its panel.
 */
export function Tabs<T extends string>({
  tabs,
  active,
  onChange,
}: {
  tabs: TabSpec<T>[];
  active: T;
  onChange: (id: T) => void;
}) {
  const refs = useRef(new Map<T, HTMLButtonElement>());

  function move(offset: number) {
    const index = tabs.findIndex((t) => t.id === active);
    // Wrap, per the ARIA authoring practices for a tablist.
    const next = tabs[(index + offset + tabs.length) % tabs.length];
    onChange(next.id);
    refs.current.get(next.id)?.focus();
  }

  function jump(to: 0 | -1) {
    const next = to === 0 ? tabs[0] : tabs[tabs.length - 1];
    onChange(next.id);
    refs.current.get(next.id)?.focus();
  }

  function onKeyDown(event: React.KeyboardEvent) {
    const handlers: Record<string, () => void> = {
      ArrowRight: () => move(1),
      ArrowLeft: () => move(-1),
      Home: () => jump(0),
      End: () => jump(-1),
    };
    const handler = handlers[event.key];
    if (!handler) return;
    event.preventDefault();
    handler();
  }

  return (
    <div
      role="tablist"
      aria-label="Admin sections"
      onKeyDown={onKeyDown}
      className="flex flex-wrap items-center gap-1 rounded-field bg-soft p-1"
    >
      {tabs.map((tab) => {
        const on = active === tab.id;
        return (
          <Fragment key={tab.id}>
            {tab.startsGroup && (
              <span
                aria-hidden="true"
                className="mx-1.5 hidden h-6 w-px flex-none bg-border sm:block"
              />
            )}
            <button
              ref={(node) => {
                if (node) refs.current.set(tab.id, node);
                else refs.current.delete(tab.id);
              }}
              role="tab"
              type="button"
              id={tabButtonId(tab.id)}
              aria-selected={on}
              aria-controls={tabPanelId(tab.id)}
              // Roving tabindex: one stop for the whole bar, arrows do the rest.
              tabIndex={on ? 0 : -1}
              onClick={() => onChange(tab.id)}
              className={`inline-flex h-11 items-center gap-2 rounded-[10px] px-4 text-small font-bold transition-colors duration-150 ${
                on ? "bg-surface text-ink" : "text-secondary hover:text-ink"
              }`}
            >
              <Icon name={tab.icon} size={17} strokeWidth={2} aria-hidden="true" />
              {tab.label}
              {tab.badge !== undefined && tab.badge > 0 && (
                <span
                  className="inline-flex h-5 min-w-5 items-center justify-center rounded-full bg-signal px-1.5 text-micro font-extrabold text-white"
                  aria-label={
                    tab.badgeLabel ? `${tab.badge} ${tab.badgeLabel}` : undefined
                  }
                >
                  {tab.badge}
                </span>
              )}
            </button>
          </Fragment>
        );
      })}
    </div>
  );
}

export function SearchInput({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  const id = useId();
  return (
    <div className="relative flex-1 sm:max-w-xs">
      <Icon
        name="search"
        size={17}
        strokeWidth={2}
        className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-muted"
      />
      <input
        id={id}
        type="search"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        aria-label={placeholder}
        className="h-11 w-full rounded-field border border-border bg-surface pl-10 pr-3.5 text-small text-ink transition-colors duration-150 placeholder:text-muted hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
      />
    </div>
  );
}

/** A small segmented filter (status / verification). */
export function FilterChips<T extends string>({
  options,
  active,
  onChange,
}: {
  options: { id: T; label: string }[];
  active: T;
  onChange: (id: T) => void;
}) {
  return (
    <div className="flex flex-wrap gap-1.5">
      {options.map((option) => {
        const on = active === option.id;
        return (
          <button
            key={option.id}
            type="button"
            onClick={() => onChange(option.id)}
            aria-pressed={on}
            className={`h-11 rounded-full border px-4 text-micro font-bold transition-colors duration-150 ${
              on
                ? "border-signal bg-tint text-tint-ink"
                : "border-border text-secondary hover:border-slate hover:text-ink"
            }`}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}

/** When this view last read the server. Every panel that can go stale shows it. */
export function UpdatedStamp({ at }: { at: Date | null }) {
  if (!at) return null;
  return (
    <span className="hidden text-micro text-muted sm:inline">
      Updated{" "}
      {at.toLocaleTimeString(undefined, {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      })}
    </span>
  );
}

/** The one refresh control. Panels compose this rather than re-cutting it. */
export function RefreshButton({
  onRefresh,
  busy,
  label = "Refresh now",
}: {
  onRefresh: () => void;
  busy: boolean;
  label?: string;
}) {
  return (
    <button
      type="button"
      onClick={onRefresh}
      aria-label={label}
      className="inline-flex h-11 w-11 items-center justify-center rounded-field border border-border text-secondary transition-colors duration-150 hover:border-slate hover:text-ink"
    >
      <Icon
        name="refresh"
        size={16}
        strokeWidth={2.2}
        className={busy ? "animate-spin" : ""}
      />
    </button>
  );
}

/** A live/paused auto-refresh toggle with the last-updated time. */
export function RefreshBar({
  live,
  onToggle,
  onRefresh,
  updatedAt,
  busy,
}: {
  live: boolean;
  onToggle: () => void;
  onRefresh: () => void;
  updatedAt: Date | null;
  busy: boolean;
}) {
  return (
    <div className="flex items-center gap-3">
      <UpdatedStamp at={updatedAt} />
      <RefreshButton onRefresh={onRefresh} busy={busy} />
      <button
        type="button"
        onClick={onToggle}
        aria-pressed={live}
        className={`inline-flex h-11 items-center gap-2 rounded-full border px-4 text-micro font-bold transition-colors duration-150 ${
          live
            ? "border-signal bg-tint text-tint-ink"
            : "border-border text-secondary hover:border-slate"
        }`}
      >
        <span
          aria-hidden="true"
          className={`h-1.5 w-1.5 rounded-full ${live ? "animate-pulse bg-signal" : "bg-muted"}`}
        />
        {live ? "Live" : "Paused"}
      </button>
    </div>
  );
}

/** A labelled on/off switch — used by the launch controls. */
export function Toggle({
  checked,
  onChange,
  label,
  hint,
  disabled,
}: {
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
  hint?: string;
  disabled?: boolean;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  return (
    <div className="flex items-start justify-between gap-5">
      <div className="min-w-0">
        <label htmlFor={id} className="text-small font-bold text-ink">
          {label}
        </label>
        {hint && (
          <p id={hintId} className="mt-1 text-micro text-secondary">
            {hint}
          </p>
        )}
      </div>
      {/* The visible track is 28px, but the button is padded out to a 44px
          target — the switch reads small and still takes a thumb. */}
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={checked}
        aria-describedby={hint ? hintId : undefined}
        disabled={disabled}
        onClick={() => onChange(!checked)}
        className="group relative -my-2 grid h-11 w-12 flex-none place-items-center disabled:pointer-events-none disabled:opacity-55"
      >
        <span
          aria-hidden="true"
          className={`relative block h-7 w-12 rounded-full transition-colors duration-200 ${
            checked ? "bg-signal" : "bg-border"
          }`}
        >
          {/* `left-0` is load-bearing: without it the knob falls back to its
              static position, which a button's inherited `text-align: center`
              puts at the middle of the track — so the offset below lands it
              half-way off the end. Anchor first, then translate. */}
          <span
            className={`absolute left-0 top-1 h-5 w-5 rounded-full border border-slate/25 bg-surface transition-transform duration-200 ease-[var(--ease-out-quart)] ${
              checked ? "translate-x-6" : "translate-x-1"
            }`}
          />
        </span>
      </button>
    </div>
  );
}

/**
 * A two-step inline confirm for an action that can't be undone.
 *
 * The house pattern (see `developers/key-card.tsx`) — the trigger swaps for a
 * committed verb plus a way out, and the consequence appears *with* the choice
 * rather than after it. Deliberately not a modal: the system has none, and a
 * dialog that can be dismissed by reflex is weaker than a button whose label
 * states what is about to happen.
 *
 * `confirmLabel` should name the consequence and its scale ("Yes, send to 4,182
 * people"), never a bare "Confirm".
 */
export function ConfirmAction({
  label,
  confirmLabel,
  consequence,
  tone = "primary",
  busy,
  disabled,
  onConfirm,
  armed,
  onArmedChange,
}: {
  label: React.ReactNode;
  confirmLabel: React.ReactNode;
  consequence: React.ReactNode;
  tone?: "primary" | "danger";
  busy?: boolean;
  disabled?: boolean;
  onConfirm: () => void;
  armed: boolean;
  onArmedChange: (armed: boolean) => void;
}) {
  const id = useId();

  // Explicit `type="button"` on both: these live inside forms, and arming a
  // confirm must not also fire the form's submit.
  if (!armed) {
    return (
      <Button type="button" disabled={disabled} onClick={() => onArmedChange(true)}>
        {label}
      </Button>
    );
  }

  return (
    <div className="flex flex-col gap-3">
      <p
        id={id}
        role="alert"
        className="flex items-start gap-2 rounded-field border border-[#f0dfc0] bg-[#fbf1de] p-3.5 text-small font-semibold text-[#8a5e13]"
      >
        <Icon name="alert" size={17} strokeWidth={2.2} className="mt-px flex-none" />
        <span>{consequence}</span>
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant={tone === "danger" ? "danger" : "primary"}
          busy={busy}
          onClick={onConfirm}
          aria-describedby={id}
          autoFocus
        >
          {confirmLabel}
        </Button>
        <button
          type="button"
          onClick={() => onArmedChange(false)}
          className="px-3 py-3 text-small font-bold text-secondary transition-colors hover:text-ink"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}

/** A titled card — the section container for the launch/region/broadcast views. */
export function Panel({
  title,
  description,
  action,
  children,
}: {
  title: string;
  description?: string;
  action?: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <section className="rounded-card border border-border bg-surface p-5 sm:p-6 w-full">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          {/* One heading scale across the console: this matches the Overview
              section headings rather than sitting at body size beside its own
              description. */}
          <h2 className="text-heading text-ink">{title}</h2>
          {description && (
            <p className="measure mt-1.5 text-small text-secondary">{description}</p>
          )}
        </div>
        {action}
      </div>
      <div className="mt-5">{children}</div>
    </section>
  );
}

export function EmptyState({
  icon,
  title,
  body,
}: {
  icon: IconName;
  title: string;
  body: string;
}) {
  return (
    <div className="rounded-card border border-dashed border-border px-6 py-14 text-center">
      <Icon name={icon} size={26} strokeWidth={1.6} className="mx-auto text-muted" />
      <p className="mt-3 text-body font-extrabold text-ink">{title}</p>
      <p className="measure mx-auto mt-1.5 text-small text-secondary">{body}</p>
    </div>
  );
}

/** Pagination footer shared by both tables. */
export function Pager({
  offset,
  limit,
  total,
  onOffset,
}: {
  offset: number;
  limit: number;
  total: number;
  onOffset: (offset: number) => void;
}) {
  if (total === 0) return null;
  const from = offset + 1;
  const to = Math.min(offset + limit, total);
  const canPrev = offset > 0;
  const canNext = to < total;
  return (
    <div className="mt-5 flex items-center justify-between">
      <p className="text-micro text-muted">
        {from}–{to} of {total}
      </p>
      <div className="flex gap-2">
        <button
          type="button"
          disabled={!canPrev}
          onClick={() => onOffset(Math.max(0, offset - limit))}
          className="inline-flex h-11 items-center gap-1.5 rounded-field border border-border px-3.5 text-micro font-bold text-ink transition-colors hover:border-slate disabled:pointer-events-none disabled:opacity-45"
        >
          <Icon name="chevronLeft" size={15} strokeWidth={2.2} />
          Prev
        </button>
        <button
          type="button"
          disabled={!canNext}
          onClick={() => onOffset(offset + limit)}
          className="inline-flex h-11 items-center gap-1.5 rounded-field border border-border px-3.5 text-micro font-bold text-ink transition-colors hover:border-slate disabled:pointer-events-none disabled:opacity-45"
        >
          Next
          <Icon name="chevronRight" size={15} strokeWidth={2.2} />
        </button>
      </div>
    </div>
  );
}

/** Short relative time ("3m ago"), falling back to an absolute date. */
export function relativeTime(iso: string | null): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  const diff = Date.now() - date.getTime();
  const mins = Math.round(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.round(hours / 24);
  if (days < 7) return `${days}d ago`;
  return date.toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/* ------------------------------------------------------------- tracking ---
   Two different strings, and the difference matters when someone in support is
   reading them out loud:

   - The **reference** (SOMA-1A2B3C4D) is display only. The backend derives it
     in tracking/service.py::_reference and it is what a sender quotes.
   - The **delivery id** is the actual lookup key. GET /track/{delivery_id}
     takes a UUID, so the short reference will NOT resolve if pasted into the
     tracking page.

   Everything below therefore shows the reference but copies the id (or a full
   link built from it), so nothing an operator hands to a customer is a dead
   string.
   -------------------------------------------------------------------------- */

/** Mirrors backend `_reference` — keep the two in step. */
export function trackingReference(deliveryId: string): string {
  return `SOMA-${deliveryId.replace(/-/g, "").slice(0, 8).toUpperCase()}`;
}

/** The customer-facing tracking URL for a delivery. */
export function trackingUrl(deliveryId: string): string {
  const origin = typeof window === "undefined" ? "" : window.location.origin;
  return `${origin}/track?id=${encodeURIComponent(deliveryId)}`;
}

/** Compact, non-interactive reference chip — safe to nest inside a row button. */
export function TrackingRefChip({ deliveryId }: { deliveryId: string }) {
  return (
    <span
      className="rounded-full bg-soft px-2 py-0.5 font-mono text-micro font-bold tracking-[0.02em] text-slate"
      title="Tracking reference — quote this to a customer"
    >
      {trackingReference(deliveryId)}
    </span>
  );
}

/**
 * The full tracking block for an expanded row: reference, the id that actually
 * resolves, and one click each to copy the link or open it.
 */
export function TrackingPanel({ deliveryId }: { deliveryId: string }) {
  return (
    <div>
      <h3 className="text-micro font-bold uppercase tracking-[0.06em] text-muted">
        Tracking
      </h3>
      <div className="mt-3 flex flex-col gap-2">
        <div className="flex items-center justify-between gap-4 text-small">
          <span className="text-secondary">Reference</span>
          <span className="font-mono font-bold text-ink">
            {trackingReference(deliveryId)}
          </span>
        </div>
        <div className="flex items-start justify-between gap-4 text-small">
          <span className="flex-none text-secondary">Tracking ID</span>
          <code className="min-w-0 break-all text-right font-mono text-micro text-ink">
            {deliveryId}
          </code>
        </div>
        <div className="mt-1 flex flex-wrap gap-2">
          <CopyChip value={deliveryId} label="tracking ID">
            Copy ID
          </CopyChip>
          <CopyChip value={trackingUrl(deliveryId)} label="tracking link">
            Copy link
          </CopyChip>
          <a
            href={`/track?id=${encodeURIComponent(deliveryId)}`}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-field border border-border bg-surface px-3 py-1.5 text-micro font-bold text-ink transition-colors duration-150 hover:border-signal"
          >
            <Icon name="pin" size={14} strokeWidth={2.2} />
            Open
          </a>
        </div>
      </div>
    </div>
  );
}

/** Small copy button. Falls back silently — the value is selectable anyway. */
function CopyChip({
  value,
  label,
  children,
}: {
  value: string;
  label: string;
  children: React.ReactNode;
}) {
  const [copied, setCopied] = useState(false);

  const copy = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard blocked (insecure origin, denied permission) — the value is
      // rendered above and can still be selected by hand.
    }
  }, [value]);

  return (
    <button
      type="button"
      onClick={copy}
      aria-label={`Copy ${label}`}
      aria-live="polite"
      className="inline-flex items-center gap-1.5 rounded-field border border-border bg-surface px-3 py-1.5 text-micro font-bold text-ink transition-colors duration-150 hover:border-slate"
    >
      <Icon name={copied ? "check" : "copy"} size={14} strokeWidth={2.2} />
      {copied ? "Copied" : children}
    </button>
  );
}

export function money(value: number): string {
  return `GHS ${value.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}
