"use client";

import { useId, useMemo, useState } from "react";
import { Icon } from "@/components/icons";
import { ApiError, apiRequest } from "@/lib/api";
import { waitlist, type StoreCategory, type WaitlistRole } from "@/content/site";

/**
 * "Reserve your spot" — the pre-launch signup.
 *
 * OkadaDrop is three products wearing one name: a buyer waiting for the app to
 * open, a seller waiting to switch their shop on, a rider waiting for work.
 * They are not owed the same promise, so the role isn't a field tacked onto the
 * end of the form — it is the first control, and choosing it rewrites the lead
 * and the four things we're committing to. One section, three pitches.
 *
 * The card is the page's only dark panel inside a light section. That inversion
 * is the point: it is the one thing on this page we want pressed.
 */
export function Waitlist() {
  const [role, setRole] = useState<WaitlistRole>("buyer");
  const active = useMemo(
    () => waitlist.roles.find((r) => r.id === role) ?? waitlist.roles[0],
    [role],
  );

  return (
    <section id="waitlist" className="section-y bg-surface">
      <div className="page grid items-center gap-x-16 gap-y-12 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.92fr)]">
        <div>
          <h2 className="reveal max-w-[15ch] text-h2 text-ink">
            {waitlist.heading}
          </h2>
          <p
            className="reveal measure mt-5 text-lead text-secondary"
            style={{ "--i": 1 } as React.CSSProperties}
          >
            {active.lead}
          </p>

          <ul className="mt-9 flex flex-col gap-4">
            {active.perks.map((perk, i) => (
              <li
                // Keyed by position, not content, on purpose. The page's reveal
                // observer collects `.reveal` elements once on mount, so a node
                // that remounts is never observed and stays at opacity 0 — and
                // keying on `perk.strong` would remount all four on every role
                // switch. The list is a fixed four slots that never reorder;
                // switching role rewrites them in place.
                key={i}
                className="reveal flex items-start gap-3.5"
                style={{ "--i": i + 1 } as React.CSSProperties}
              >
                <span
                  aria-hidden="true"
                  className="mt-0.5 grid h-6 w-6 flex-none place-items-center rounded-full bg-tint text-tint-ink"
                >
                  <Icon name="check" size={14} strokeWidth={3} />
                </span>
                <span className="text-body text-secondary">
                  <strong className="font-extrabold text-ink">{perk.strong}</strong>{" "}
                  {perk.rest}
                </span>
              </li>
            ))}
          </ul>
        </div>

        <ReserveCard role={role} onRoleChange={setRole} />
      </div>
    </section>
  );
}

/* -------------------------------------------------------------------------- */

type Status =
  | { kind: "idle" }
  | { kind: "sending" }
  | { kind: "done"; repeat: boolean; position: number }
  | { kind: "error"; message: string };

type JoinResponse = {
  status: "joined" | "already_on_list";
  role: WaitlistRole;
  position: number;
};

// Deliberately loose, and deliberately the same shape check the API applies —
// a field that rejects an address the server would have accepted is worse than
// one that lets a typo through to a real answer.
const EMAIL = /^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$/;
// Ghanaian mobile numbers as people type them: 024 412 3456, +233 24 412 3456.
const PHONE = /^(?:\+?233|0)\d{9}$/;

function ReserveCard({
  role,
  onRoleChange,
}: {
  role: WaitlistRole;
  onRoleChange: (role: WaitlistRole) => void;
}) {
  const [firstName, setFirstName] = useState("");
  const [lastName, setLastName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [location, setLocation] = useState("");
  const [categories, setCategories] = useState<StoreCategory[]>([]);
  const [status, setStatus] = useState<Status>({ kind: "idle" });

  const sending = status.kind === "sending";

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (sending) return;

    const trimmedPhone = phone.replace(/[\s\-()]/g, "");
    if (!EMAIL.test(email.trim())) {
      setStatus({ kind: "error", message: "Check that email address — it doesn't look right." });
      return;
    }
    if (trimmedPhone && !PHONE.test(trimmedPhone)) {
      setStatus({
        kind: "error",
        message: "That number doesn't look Ghanaian. Try 024 412 3456.",
      });
      return;
    }

    setStatus({ kind: "sending" });
    try {
      const result = await apiRequest<JoinResponse>("/waitlist", {
        method: "POST",
        body: {
          role,
          first_name: firstName.trim(),
          last_name: lastName.trim(),
          email: email.trim(),
          phone: trimmedPhone || null,
          source: "web",
          location: location.trim() || null,
          // Only a seller stocks anything. The server drops categories for
          // other roles anyway, but sending them clean keeps the payload honest.
          categories: role === "seller" ? categories : [],
        },
      });
      setStatus({
        kind: "done",
        repeat: result.status === "already_on_list",
        position: result.position,
      });
    } catch (error) {
      // The API's own words when it has any; a plain sentence when it doesn't,
      // because "Request validation failed." is not something to show a person.
      const message =
        error instanceof ApiError && error.code !== "validation_error"
          ? error.message
          : "We couldn't save that just now. Try again in a moment.";
      setStatus({ kind: "error", message });
    }
  }

  return (
    <div className="on-field reveal relative isolate overflow-hidden rounded-card bg-field p-7 text-on-field sm:p-9">
      {/* The Signal Glow, once. Same move as the hero, a third of the size. */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-16 -top-24 -z-10 h-64 w-64 opacity-70"
        style={{
          background:
            "radial-gradient(closest-side, rgba(61,217,139,0.22), rgba(61,217,139,0) 70%)",
        }}
      />

      {status.kind === "done" ? (
        <Reserved repeat={status.repeat} position={status.position} />
      ) : (
        <form onSubmit={submit} noValidate>
          <h3 className="text-h3 font-extrabold text-on-field">Reserve your spot</h3>
          <p className="mt-2 text-small text-on-field-secondary">{waitlist.note}</p>

          <RolePicker role={role} onChange={onRoleChange} disabled={sending} />

          <div className="mt-3 grid gap-3 sm:grid-cols-2">
            <TextField
              label="First name"
              value={firstName}
              onChange={setFirstName}
              autoComplete="given-name"
              required
              maxLength={80}
              disabled={sending}
            />
            <TextField
              label="Last name"
              value={lastName}
              onChange={setLastName}
              autoComplete="family-name"
              required
              maxLength={80}
              disabled={sending}
            />
          </div>
          <div className="mt-3 grid gap-3">
            <TextField
              label="Email address"
              type="email"
              value={email}
              onChange={setEmail}
              autoComplete="email"
              inputMode="email"
              required
              maxLength={255}
              disabled={sending}
            />
            <TextField
              label="WhatsApp number (optional)"
              type="tel"
              value={phone}
              onChange={setPhone}
              autoComplete="tel"
              inputMode="tel"
              placeholder="024 412 3456"
              maxLength={20}
              disabled={sending}
            />
          </div>
          <div className="mt-3 grid gap-3">
            <TextField
              label={waitlist.location.label}
              value={location}
              onChange={setLocation}
              autoComplete="address-level2"
              placeholder={waitlist.location.placeholder}
              maxLength={120}
              disabled={sending}
            />
          </div>

          {/* A seller is the only role that stocks anything, so the taxonomy
              only appears for them — a buyer or rider never sees a field that
              isn't theirs to fill in. */}
          {role === "seller" && (
            <CategoryPicker
              selected={categories}
              onChange={setCategories}
              disabled={sending}
            />
          )}

          {status.kind === "error" && (
            <p
              role="alert"
              className="mt-4 flex items-start gap-2.5 rounded-field border border-field-line bg-field-raise px-4 py-3 text-small text-on-field"
            >
              <Icon
                name="alert"
                size={17}
                className="mt-0.5 flex-none text-signal-bright"
              />
              {status.message}
            </p>
          )}

          <button
            type="submit"
            disabled={sending}
            className="mt-5 inline-flex h-14 w-full items-center justify-center gap-2.5 rounded-button bg-signal-bright px-6 text-body font-extrabold tracking-[-0.015em] text-field transition-[opacity,transform] duration-200 hover:opacity-90 disabled:opacity-60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-signal-bright"
          >
            {sending ? (
              <>
                <span
                  aria-hidden="true"
                  className="h-4 w-4 animate-spin rounded-full border-2 border-current border-r-transparent opacity-70 motion-reduce:animate-none"
                />
                Reserving…
              </>
            ) : (
              <>
                {waitlist.submit}
                <Icon name="arrowRight" size={18} strokeWidth={2.6} />
              </>
            )}
          </button>

          <p className="mt-4 text-center text-micro text-on-field-muted">
            {waitlist.fine_print}
          </p>
        </form>
      )}
    </div>
  );
}

/**
 * The confirmation. It answers the only two questions someone has after
 * pressing the button — did that work, and where am I in the queue — and says
 * plainly when they were already on the list rather than silently re-thanking
 * them for something they did last week.
 */
function Reserved({ repeat, position }: { repeat: boolean; position: number }) {
  return (
    <div className="py-4 text-center" role="status">
      <span className="mx-auto grid h-14 w-14 place-items-center rounded-full bg-signal-bright text-field">
        <Icon name="check" size={26} strokeWidth={3} />
      </span>
      <h3 className="mt-5 text-h3 font-extrabold text-on-field">
        {repeat ? "You're already on the list" : "Your spot is reserved"}
      </h3>
      <p className="measure mx-auto mt-3 text-body text-on-field-secondary">
        {repeat
          ? "We've updated your details and kept your original place."
          : "We'll email your invite the day we open, and message you on WhatsApp if you left a number."}
      </p>
      <p className="mt-6 inline-flex items-baseline gap-2 rounded-full border border-field-line bg-field-raise px-4 py-2">
        <span className="text-micro font-bold tracking-[0.02em] text-on-field-muted">
          YOU&rsquo;RE NUMBER
        </span>
        <span className="text-lead font-extrabold tabular-nums text-signal-bright">
          {position}
        </span>
      </p>
    </div>
  );
}

/**
 * The role picker: three radios, drawn as a segmented control.
 *
 * Radios rather than buttons because that is what this is — one choice from
 * three, arrow keys move between them, and the group announces itself with a
 * name. A row of `<button>`s would look identical and tell a screen reader
 * nothing about the choice being made.
 */
function RolePicker({
  role,
  onChange,
  disabled,
}: {
  role: WaitlistRole;
  onChange: (role: WaitlistRole) => void;
  disabled: boolean;
}) {
  const name = useId();
  return (
    <fieldset className="mt-6" disabled={disabled}>
      <legend className="text-small font-bold tracking-label text-on-field">
        I&rsquo;m joining as
      </legend>
      <div className="mt-2.5 grid grid-cols-3 gap-1 rounded-field border border-field-line bg-field-raise p-1">
        {waitlist.roles.map((option) => {
          const selected = option.id === role;
          return (
            <label
              key={option.id}
              className={`flex h-11 cursor-pointer items-center justify-center rounded-[10px] px-2 text-small font-bold transition-colors duration-150 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-signal-bright ${
                selected
                  ? "bg-field text-signal-bright"
                  : "text-on-field-secondary hover:text-on-field"
              }`}
            >
              <input
                type="radio"
                name={name}
                value={option.id}
                checked={selected}
                onChange={() => onChange(option.id)}
                className="sr-only"
              />
              {/* The tab is short enough to fit three across on a phone; the
                  full sentence is what the choice is actually called. */}
              <span aria-hidden="true">{option.tab}</span>
              <span className="sr-only">{option.label}</span>
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

/**
 * The seller's categories: the marketplace taxonomy, as a set of toggles.
 *
 * Checkboxes, not radios — a shop is rarely one thing, so more than one may be
 * on at once, and a screen reader is told this is a group of independent
 * choices. Drawn as chips to match the segmented role picker above, and grouped
 * in a `fieldset` so the legend names what the whole set is asking.
 */
function CategoryPicker({
  selected,
  onChange,
  disabled,
}: {
  selected: StoreCategory[];
  onChange: (categories: StoreCategory[]) => void;
  disabled: boolean;
}) {
  function toggle(id: StoreCategory) {
    // Rebuild from the canonical order so the stored list never depends on the
    // order things were clicked in.
    onChange(
      waitlist.categories.options
        .map((o) => o.id)
        .filter((cid) => (cid === id ? !selected.includes(id) : selected.includes(cid))),
    );
  }

  return (
    <fieldset className="mt-6" disabled={disabled}>
      <legend className="text-small font-bold tracking-label text-on-field">
        {waitlist.categories.legend}
      </legend>
      <p className="mt-1 text-micro text-on-field-muted">{waitlist.categories.hint}</p>
      <div className="mt-2.5 flex flex-wrap gap-2">
        {waitlist.categories.options.map((option) => {
          const on = selected.includes(option.id);
          return (
            <label
              key={option.id}
              className={`flex h-11 cursor-pointer items-center gap-2 rounded-field border px-3.5 text-small font-bold transition-colors duration-150 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-signal-bright ${
                on
                  ? "border-signal-bright bg-field text-signal-bright"
                  : "border-field-line bg-field-raise text-on-field-secondary hover:text-on-field"
              }`}
            >
              <input
                type="checkbox"
                value={option.id}
                checked={on}
                onChange={() => toggle(option.id)}
                className="sr-only"
              />
              <span
                aria-hidden="true"
                className={`grid h-4 w-4 flex-none place-items-center rounded-[5px] border transition-colors duration-150 ${
                  on ? "border-signal-bright bg-signal-bright text-field" : "border-field-line"
                }`}
              >
                {on && <Icon name="check" size={11} strokeWidth={3.5} />}
              </span>
              {option.label}
            </label>
          );
        })}
      </div>
    </fieldset>
  );
}

/**
 * One field on the dark card.
 *
 * The label is visible, not a placeholder. A placeholder-only form loses its
 * labels the moment someone starts typing, which is exactly when a person
 * filling in four fields on a phone needs to know which one they are in.
 */
function TextField({
  label,
  value,
  onChange,
  type = "text",
  ...rest
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  type?: "text" | "email" | "tel";
} & Omit<
  React.InputHTMLAttributes<HTMLInputElement>,
  "value" | "onChange" | "type"
>) {
  const id = useId();
  return (
    <div>
      <label
        htmlFor={id}
        className="block text-micro font-bold tracking-label text-on-field-secondary"
      >
        {label}
      </label>
      <input
        {...rest}
        id={id}
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        // 48px, the same target as the app's own fields.
        className="mt-1.5 h-12 w-full rounded-field border border-field-line bg-field-raise px-4 text-body text-on-field transition-colors duration-150 placeholder:text-on-field-muted hover:border-field-line-hi focus:border-signal-bright focus:outline-none disabled:opacity-60"
      />
    </div>
  );
}
