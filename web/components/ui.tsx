"use client";

import { useCallback, useId, useState } from "react";
import { Icon } from "@/components/icons";
import type { IconName } from "@/components/icons";

/** The form and feedback primitives the dashboard is built from. */

/**
 * The one busy mark. A ring rather than a label swap — a card can hold three
 * buttons sharing one async call, and replacing every label with "Working…"
 * tells the user nothing about which action is running (and changes the text
 * under a screen reader's cursor). Reduced motion keeps the ring and drops the
 * spin: still a visible "something is happening", no rotation.
 */
export function Spinner({ className = "" }: { className?: string }) {
  return (
    <span
      aria-hidden="true"
      className={`h-4 w-4 flex-none animate-spin rounded-full border-2 border-current border-r-transparent opacity-70 motion-reduce:animate-none ${className}`}
    />
  );
}

/**
 * A panel's section marker, and a real `<h2>`.
 *
 * It exists because the alternative kept being a `<p class="font-bold">` at the
 * exact size and weight of the field labels underneath it — so a section and
 * one of its own fields read at the same rank, and a screen reader navigating
 * by heading found a single `<h1>` for a page with four sections on it. A
 * section is a step up in size from the things inside it, and it is a heading.
 */
export function SectionTitle({
  children,
  hint,
  action,
  id,
}: {
  children: React.ReactNode;
  hint?: string;
  /** A control belonging to the section as a whole, parked on the same line. */
  action?: React.ReactNode;
  id?: string;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
      <div className="min-w-0">
        <h2
          id={id}
          className="text-body font-extrabold tracking-[-0.02em] text-ink"
        >
          {children}
        </h2>
        {hint && <p className="mt-1 text-micro text-muted">{hint}</p>}
      </div>
      {action}
    </div>
  );
}

/** How close to `maxLength` the count appears. Before that it is noise: a
 *  counter pinned to a field nobody is near the end of just adds a number to
 *  read on every row. */
const COUNTER_WINDOW = 25;

function CharacterCount({ value, max }: { value: string; max: number }) {
  if (max - value.length > COUNTER_WINDOW) return null;
  const left = max - value.length;
  return (
    // Visual only. The limit itself is in the field's description, where it is
    // known *before* you start typing; a live count that re-announces on every
    // keystroke is worse than useless to a screen reader.
    <span
      aria-hidden="true"
      className={`ml-auto flex-none text-micro tabular-nums ${
        left === 0 ? "font-bold text-ink" : "text-muted"
      }`}
    >
      {left} left
    </span>
  );
}

export function Field({
  label,
  hint,
  type = "text",
  value,
  onChange,
  ...rest
}: {
  label: string;
  hint?: string;
  type?: "text" | "email" | "password" | "url";
  value: string;
  onChange: (value: string) => void;
} & Omit<
  React.InputHTMLAttributes<HTMLInputElement>,
  "value" | "onChange" | "type"
>) {
  const id = useId();
  const hintId = `${id}-hint`;
  const limit = typeof rest.maxLength === "number" ? rest.maxLength : null;
  const described = hint || limit !== null ? hintId : undefined;
  return (
    <div>
      <label
        htmlFor={id}
        className="block text-small font-bold tracking-label text-ink"
      >
        {label}
      </label>
      <input
        {...rest}
        id={id}
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-describedby={described}
        // 48px tall: the same target size as the app's fields, so this doesn't
        // read as a web form bolted onto a product built for thumbs.
        //
        // The border shift is the *mouse* affordance; the ring is the keyboard
        // one. A 1px hue change is not a focus indicator you can follow across
        // a nine-field form, so `focus-visible` keeps the global ring.
        className="mt-2 h-12 w-full rounded-field border border-border bg-surface px-4 text-body text-ink transition-colors duration-150 placeholder:text-muted hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
      />
      {described && (
        <p className="mt-1.5 flex items-baseline gap-3 text-micro text-muted">
          <span id={hintId}>
            {hint}
            {limit !== null && (
              <span className="sr-only"> Up to {limit} characters.</span>
            )}
          </span>
          {limit !== null && <CharacterCount value={value} max={limit} />}
        </p>
      )}
    </div>
  );
}

/**
 * Field's sibling for prose. Exists because a hand-rolled `<label>` + `<textarea>`
 * is exactly where the id pairing gets forgotten — and a 2000-character
 * description typed into a single-line input is the other half of the same gap.
 * Anything multi-line uses this; anything one-line uses Field.
 */
export function TextArea({
  label,
  hint,
  value,
  onChange,
  rows = 3,
  ...rest
}: {
  label: string;
  hint?: string;
  value: string;
  onChange: (value: string) => void;
  rows?: number;
} & Omit<
  React.TextareaHTMLAttributes<HTMLTextAreaElement>,
  "value" | "onChange" | "rows"
>) {
  const id = useId();
  const hintId = `${id}-hint`;
  const limit = typeof rest.maxLength === "number" ? rest.maxLength : null;
  const described = hint || limit !== null ? hintId : undefined;
  return (
    <div>
      <label
        htmlFor={id}
        className="block text-small font-bold tracking-label text-ink"
      >
        {label}
      </label>
      <textarea
        {...rest}
        id={id}
        rows={rows}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-describedby={described}
        className="mt-2 w-full rounded-field border border-border bg-surface px-4 py-3 text-body text-ink transition-colors duration-150 placeholder:text-muted hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
      />
      {described && (
        <p className="mt-1.5 flex items-baseline gap-3 text-micro text-muted">
          <span id={hintId}>
            {hint}
            {limit !== null && (
              <span className="sr-only"> Up to {limit} characters.</span>
            )}
          </span>
          {limit !== null && <CharacterCount value={value} max={limit} />}
        </p>
      )}
    </div>
  );
}

/** Field's sibling for a closed set of choices — same label, height and focus. */
export function Select<T extends string>({
  label,
  hint,
  value,
  options,
  onChange,
}: {
  label: string;
  hint?: string;
  value: T;
  options: readonly { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  return (
    <div>
      <label
        htmlFor={id}
        className="block text-small font-bold tracking-label text-ink"
      >
        {label}
      </label>
      {/* `appearance-none` strips the native indicator, so the chevron below
          puts it back. Without it this reads as a text input and never gets
          opened — which on the broadcast composer means the default audience
          (the widest one) ships unexamined. */}
      <div className="relative mt-2">
        <select
          id={id}
          value={value}
          onChange={(e) => onChange(e.target.value as T)}
          aria-describedby={hint ? hintId : undefined}
          className="h-12 w-full appearance-none rounded-field border border-border bg-surface pl-4 pr-11 text-body text-ink transition-colors duration-150 hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <Icon
          name="chevronDown"
          size={18}
          strokeWidth={2.2}
          aria-hidden="true"
          className="pointer-events-none absolute right-4 top-1/2 -translate-y-1/2 text-muted"
        />
      </div>
      {hint && (
        <p id={hintId} className="mt-1.5 text-micro text-muted">
          {hint}
        </p>
      )}
    </div>
  );
}

export function Button({
  children,
  variant = "primary",
  busy = false,
  ...rest
}: {
  children: React.ReactNode;
  variant?: "primary" | "secondary" | "danger";
  busy?: boolean;
} & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  // Busy and disabled are different things (DESIGN.md §5, Buttons). Busy keeps
  // the fill and the glow — the action is happening — and adds a spinner beside
  // the label it already had. Disabled has no action behind it, so it drops to a
  // flat fill with a muted label: unmistakably inert, still readable.
  const inert = rest.disabled && !busy;
  const tone = inert
    ? {
        primary: "bg-soft text-muted shadow-none",
        secondary: "border border-divider text-muted",
        danger: "border border-divider text-muted",
      }[variant]
    : {
        primary:
          "bg-signal text-white shadow-[0_10px_22px_rgba(0,128,72,0.28)] hover:bg-[#00693c]",
        secondary: "border border-border text-ink hover:border-slate",
        danger: "border border-[#f0cfce] text-[#a3211e] hover:bg-[#fdf3f2]",
      }[variant];

  return (
    <button
      {...rest}
      disabled={busy || rest.disabled}
      aria-busy={busy || undefined}
      className={`inline-flex h-12 items-center justify-center gap-2 rounded-button px-5 text-small font-bold transition-[transform,background-color,border-color,color] duration-200 ease-[var(--ease-out-quart)] active:scale-[0.97] disabled:pointer-events-none ${tone} ${rest.className ?? ""}`}
    >
      {busy && <Spinner />}
      {children}
    </button>
  );
}

/**
 * A quiet action — the third thing in a row, where a third bordered button
 * would make all three shout. Same height as Button so a row stays on one
 * baseline, and the same 44px+ hit area.
 */
export function QuietButton({
  children,
  tone = "neutral",
  busy = false,
  ...rest
}: {
  children: React.ReactNode;
  tone?: "neutral" | "danger";
  busy?: boolean;
} & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  const color =
    tone === "danger"
      ? "text-[#a3211e] hover:bg-[#fdf3f2]"
      : "text-secondary hover:text-ink hover:bg-soft";
  return (
    <button
      {...rest}
      type={rest.type ?? "button"}
      disabled={busy || rest.disabled}
      aria-busy={busy || undefined}
      className={`inline-flex h-12 items-center justify-center gap-2 rounded-button px-3.5 text-small font-bold transition-colors duration-150 disabled:pointer-events-none disabled:text-muted ${color} ${rest.className ?? ""}`}
    >
      {busy && <Spinner />}
      {children}
    </button>
  );
}

export function Notice({
  tone,
  icon,
  children,
  action,
}: {
  /**
   * `info` exists because "finish setting up" is not a failure. Styling a
   * first-run instruction as a red alert tells a new user something has gone
   * wrong on a screen where nothing has. It stays neutral rather than taking a
   * new hue: Signal Green means go/active/live, and the palette has no third
   * accent to spend on this.
   */
  tone: "error" | "success" | "info";
  icon?: IconName;
  children: React.ReactNode;
  /** An inline recovery affordance — Retry, mostly. Errors that have one. */
  action?: React.ReactNode;
}) {
  const style = {
    error: "border-[#f0cfce] bg-[#fdf3f2] text-[#a3211e]",
    success: "border-tint-border bg-tint text-tint-ink",
    info: "border-border bg-soft text-ink",
  }[tone];
  const defaultIcon = { error: "alert", success: "check", info: "alert" } as const;
  return (
    <div
      // assertive for errors: the reader needs to know their submit failed
      // before they try again. `info` is not a live update at all, so it takes
      // no role — announcing it would interrupt for a static instruction.
      role={tone === "error" ? "alert" : tone === "success" ? "status" : undefined}
      className={`flex flex-wrap items-start gap-x-3 gap-y-2 rounded-field border p-3.5 text-small font-semibold ${style}`}
    >
      {/* `basis` rather than `flex-1`: with only a min-w-0 floor the message
          shrinks to sit beside the action forever, and on a 390px phone a
          two-sentence error was rendering as nine lines of three words next to
          a button. A base width the row can't honour makes the action wrap
          underneath instead, which is what flex-wrap is here for. */}
      <span className="flex min-w-0 grow basis-[17rem] items-start gap-2">
        <Icon
          name={icon ?? defaultIcon[tone]}
          size={17}
          strokeWidth={2.2}
          className={`mt-px flex-none ${tone === "info" ? "text-slate" : ""}`}
        />
        <span className="min-w-0">{children}</span>
      </span>
      {action}
    </div>
  );
}

/** A secret, shown once, with the copy button it needs to be useful. */
export function CopyValue({ value, label }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);

  const copy = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Selectable either way — see CodeBlock.
    }
  }, [value]);

  return (
    <div className="flex items-stretch gap-2">
      <code className="min-w-0 flex-1 overflow-x-auto rounded-field border border-field-line bg-field px-3.5 py-3 font-mono text-small text-on-field">
        {value}
      </code>
      <button
        type="button"
        onClick={copy}
        aria-label={`Copy ${label}`}
        aria-live="polite"
        className="inline-flex flex-none items-center gap-1.5 rounded-field border border-border px-3.5 text-small font-bold text-ink transition-colors duration-150 hover:border-slate"
      >
        <Icon name={copied ? "check" : "copy"} size={16} strokeWidth={2.2} />
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

export function StatusChip({
  tone,
  children,
}: {
  tone: "live" | "revoked" | "neutral";
  children: React.ReactNode;
}) {
  const style = {
    live: "bg-tint text-tint-ink",
    revoked: "bg-soft text-muted",
    neutral: "bg-soft text-slate",
  }[tone];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-micro font-bold ${style}`}
    >
      {tone === "live" && (
        <span
          aria-hidden="true"
          className="h-1.5 w-1.5 rounded-full bg-signal"
        />
      )}
      {children}
    </span>
  );
}

/**
 * How a console is allowed to move the page.
 *
 * `scrollIntoView({behavior:"smooth"})` and its CSS twin both ignore
 * `prefers-reduced-motion`: the preference has to be read and honoured by hand,
 * or someone who asked for less motion gets a thousand-pixel animated slide
 * every time they open a record.
 */
export function scrollBehavior(): ScrollBehavior {
  return typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ? "instant"
    : "smooth";
}

/** Dates in the dashboard: short, local, and never a raw ISO string. */
export function formatDate(iso: string | null): string {
  if (!iso) return "Never";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/**
 * How long ago, for a queue that is worked in minutes.
 *
 * A day/month/year stamp is the right format for an API key and the wrong one
 * for an order: every order taken today renders the same string, so the field
 * carries no information at exactly the moment it matters most. Pair with
 * {@link formatClock} in a `title`/`<time dateTime>` so the exact moment is
 * still one hover away.
 */
export function formatRelative(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  const seconds = Math.max(0, (Date.now() - date.getTime()) / 1000);
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${Math.max(1, minutes)} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return hours === 1 ? "1 hour ago" : `${hours} hours ago`;
  const days = Math.round(hours / 24);
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  return formatDate(iso);
}

/**
 * A weekday and time a seller can read at a glance — "Monday at 18:00", or
 * "today at 21:00" when it's near enough not to need naming.
 *
 * Rendered in UTC rather than the browser's timezone, because that is the
 * clock a store's opening hours are written on: Ghana keeps GMT year-round,
 * and the backend reads the schedule the same way. Formatting these instants
 * locally would have a dashboard opened abroad report a closing time that
 * contradicts the 21:00 the seller typed two inches higher.
 *
 * Lives here rather than beside the hours editor because the store panel's top
 * block answers "when do I start taking orders again?" with the same string,
 * and two formatters for one instant is how the two blocks drift apart.
 */
export function formatWhen(iso: string): string {
  const moment = new Date(iso);
  if (Number.isNaN(moment.getTime())) return "—";
  const clock = moment.toLocaleTimeString(undefined, {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "UTC",
  });
  const days = Math.round(
    (dayStartUtc(moment) - dayStartUtc(new Date())) / 86_400_000,
  );
  if (days === 0) return `today at ${clock}`;
  if (days === 1) return `tomorrow at ${clock}`;
  const weekday = moment.toLocaleDateString(undefined, {
    weekday: "long",
    timeZone: "UTC",
  });
  return `${weekday} at ${clock}`;
}

function dayStartUtc(moment: Date): number {
  return Date.UTC(
    moment.getUTCFullYear(),
    moment.getUTCMonth(),
    moment.getUTCDate(),
  );
}

/** The exact moment, for the `title` behind a relative time. */
export function formatClock(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}
