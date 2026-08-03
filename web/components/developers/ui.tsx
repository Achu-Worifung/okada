"use client";

import { useCallback, useId, useState } from "react";
import { Icon } from "@/components/icons";

/** The form and feedback primitives the dashboard is built from. */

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
  return (
    <div>
      <label
        htmlFor={id}
        className="block text-small font-bold tracking-[-0.01em] text-ink"
      >
        {label}
      </label>
      <input
        {...rest}
        id={id}
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        aria-describedby={hint ? hintId : undefined}
        // 48px tall: the same target size as the app's fields, so this doesn't
        // read as a web form bolted onto a product built for thumbs.
        //
        // The border shift is the *mouse* affordance; the ring is the keyboard
        // one. A 1px hue change is not a focus indicator you can follow across
        // a nine-field form, so `focus-visible` keeps the global ring.
        className="mt-2 h-12 w-full rounded-field border border-border bg-surface px-4 text-body text-ink transition-colors duration-150 placeholder:text-muted hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
      />
      {hint && (
        <p id={hintId} className="mt-1.5 text-micro text-muted">
          {hint}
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
        className="block text-small font-bold tracking-[-0.01em] text-ink"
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
  const tone = {
    primary:
      "bg-signal text-white shadow-[0_10px_22px_rgba(0,128,72,0.28)] hover:bg-[#00693c]",
    secondary: "border border-border text-ink hover:border-slate",
    danger: "border border-[#f0cfce] text-[#a3211e] hover:bg-[#fdf3f2]",
  }[variant];

  return (
    <button
      {...rest}
      disabled={busy || rest.disabled}
      className={`inline-flex h-12 items-center justify-center gap-2 rounded-button px-5 text-small font-bold transition-[transform,background-color,border-color] duration-200 ease-[var(--ease-out-quart)] active:scale-[0.97] disabled:pointer-events-none disabled:opacity-55 ${tone} ${rest.className ?? ""}`}
    >
      {busy ? "Working…" : children}
    </button>
  );
}

export function Notice({
  tone,
  children,
}: {
  tone: "error" | "success";
  children: React.ReactNode;
}) {
  const error = tone === "error";
  return (
    <p
      // assertive for errors: the reader needs to know their submit failed
      // before they try again.
      role={error ? "alert" : "status"}
      className={`flex items-start gap-2 rounded-field border p-3.5 text-small font-semibold ${
        error
          ? "border-[#f0cfce] bg-[#fdf3f2] text-[#a3211e]"
          : "border-tint-border bg-tint text-tint-ink"
      }`}
    >
      <Icon
        name={error ? "alert" : "check"}
        size={17}
        strokeWidth={2.2}
        className="mt-px flex-none"
      />
      <span>{children}</span>
    </p>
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
