"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Notice,
  QuietButton,
  SectionTitle,
} from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  sellerApi,
  type OpeningHours,
  type Store,
} from "@/lib/seller-api";

const DAYS = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
] as const;

/** One row of the editor: a stretch of a day, in the `HH:MM` an `<input
 *  type="time">` speaks — which is the same string the API takes. */
type Range = { opens: string; closes: string };

/** Midnight at the *end* of a day is `24:00` to the API and `00:00` to a time
 *  input. They mean the same instant; only the input can't say so. */
function toInput(time: string): string {
  return time === "24:00" ? "00:00" : time;
}

function toDays(hours: OpeningHours[]): Range[][] {
  const days: Range[][] = DAYS.map(() => []);
  // The type says this is an array; it came from JSON, so the type is a wish.
  // `asStore` in the API client is what makes it true — this is the guard at
  // the crash site, because throwing here throws inside a `useState`
  // initialiser and takes the whole tab down with it.
  for (const window of hours ?? []) {
    days[window.weekday]?.push({
      opens: toInput(window.opens_at),
      closes: toInput(window.closes_at),
    });
  }
  return days;
}

function fromDays(days: Range[][]): OpeningHours[] {
  return days.flatMap((ranges, weekday) =>
    ranges.map((range) => ({
      weekday,
      opens_at: range.opens,
      closes_at: range.closes,
    })),
  );
}

/**
 * A weekday and time the seller can read at a glance — "Monday at 08:00", or
 * "today at 21:00" when it's near enough not to need naming.
 *
 * Rendered in UTC rather than the browser's timezone, because that is the
 * clock the hours above are written on: Ghana keeps GMT year-round, and the
 * backend reads the schedule the same way. Formatting these instants locally
 * would have a dashboard opened abroad report a closing time that contradicts
 * the 21:00 the seller typed two inches higher.
 */
function whenLabel(iso: string): string {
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

const DEFAULT_RANGE: Range = { opens: "09:00", closes: "17:00" };

/**
 * The weekly schedule that opens and closes the store on its own.
 *
 * The problem it solves is a chore: a seller who has to press "open" every
 * morning and "close" every night eventually forgets one, and a store left
 * open overnight takes orders nobody is there to cook. So the hours are
 * written once, and openness is derived from the clock — the seller's daily
 * job goes from two taps to none.
 *
 * The master switch stays where it was, on the panel above: this decides
 * *when* an open store trades, not *whether* it does.
 */
const draftKey = (storeId: string) => `soma.seller.hours-draft.${storeId}`;

type HoursDraft = { days: Range[][]; enabled: boolean };

function readDraft(storeId: string): HoursDraft | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(draftKey(storeId));
    return raw === null ? null : (JSON.parse(raw) as HoursDraft);
  } catch {
    return null;
  }
}

export function OpeningHoursEditor({
  headingId,
  token,
  store,
  onChanged,
  onAuthError,
}: {
  headingId?: string;
  token: string;
  store: Store;
  onChanged: (store: Store) => void;
  onAuthError: () => void;
}) {
  // A draft, for the same reason the profile above keeps one: this panel is
  // unmounted every time the seller looks at their orders, and a half-written
  // week is worth more than the few bytes it costs to hold on to.
  const [days, setDays] = useState<Range[][]>(
    () => readDraft(store.id)?.days ?? toDays(store.hours),
  );
  const [enabled, setEnabled] = useState(
    () => readDraft(store.id)?.enabled ?? store.hours_enabled,
  );
  const [saving, setSaving] = useState(false);
  const [pausing, setPausing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const saved = useMemo(() => toDays(store.hours), [store.hours]);
  const dirty =
    enabled !== store.hours_enabled ||
    JSON.stringify(fromDays(days)) !== JSON.stringify(fromDays(saved));
  const paused = store.closed_until !== null;

  useEffect(() => {
    try {
      if (dirty) {
        window.sessionStorage.setItem(
          draftKey(store.id),
          JSON.stringify({ days, enabled }),
        );
      } else {
        window.sessionStorage.removeItem(draftKey(store.id));
      }
    } catch {
      // Storage off: the editor still works, it just forgets on unmount.
    }
  }, [days, enabled, dirty, store.id]);

  function edit(weekday: number, update: (ranges: Range[]) => Range[]) {
    setError(null);
    setNotice(null);
    setDays((current) =>
      current.map((ranges, index) =>
        index === weekday ? update(ranges) : ranges,
      ),
    );
  }

  function handle(caught: unknown, fallback: string) {
    if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
    else setError(caught instanceof ApiError ? caught.message : fallback);
  }

  async function save() {
    setError(null);
    setNotice(null);

    const hours = fromDays(days);
    if (hours.some((h) => h.opens_at === h.closes_at)) {
      setError(
        "One of your times starts and ends at the same moment. Give it an end, or take the row out.",
      );
      return;
    }
    if (enabled && hours.length === 0) {
      setError(
        "Add the times you're open before handing over the schedule — with nothing in it, the store would never open.",
      );
      return;
    }

    setSaving(true);
    try {
      const updated = await sellerApi.updateStore(token, {
        hours,
        hours_enabled: enabled,
      });
      onChanged(updated);
      setDays(toDays(updated.hours));
      setNotice(
        updated.hours_enabled
          ? "Saved. Your store opens and closes itself from now on."
          : "Saved. You're back to opening and closing by hand.",
      );
    } catch (caught) {
      handle(caught, "Couldn't save your hours. Try again.");
    } finally {
      setSaving(false);
    }
  }

  async function togglePause() {
    setError(null);
    setNotice(null);
    setPausing(true);
    try {
      const updated = paused
        ? await sellerApi.resumeStore(token)
        : await sellerApi.pauseStore(token);
      onChanged(updated);
      setNotice(
        updated.closed_until
          ? `Paused. You're back ${whenLabel(updated.closed_until)} — nothing to remember.`
          : updated.is_open_now
            ? "You're taking orders again."
            : "Pause cleared. Your hours decide from here.",
      );
    } catch (caught) {
      handle(caught, "Couldn't change that just now. Try again.");
    } finally {
      setPausing(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <SectionTitle
        id={headingId}
        hint="Write down when you trade and the store opens and closes itself."
        action={
          <label className="inline-flex items-center gap-2.5 text-small font-semibold text-ink">
            <input
              type="checkbox"
              checked={enabled}
              onChange={(event) => {
                setEnabled(event.target.checked);
                setNotice(null);
                setError(null);
              }}
              className="h-4 w-4 accent-signal"
            />
            Follow these hours
          </label>
        }
      >
        Opening hours
      </SectionTitle>

      <StatusLine store={store} />

      <div className="flex flex-col divide-y divide-divider border-y border-divider">
        {DAYS.map((day, weekday) => {
          const ranges = days[weekday];
          const open = ranges.length > 0;
          return (
            <div
              key={day}
              className="flex flex-col gap-3 py-3.5 sm:flex-row sm:items-start sm:gap-4"
            >
              <label className="inline-flex w-40 shrink-0 items-center gap-2.5 pt-2 text-small font-semibold text-ink">
                <input
                  type="checkbox"
                  checked={open}
                  onChange={(event) =>
                    edit(weekday, () =>
                      event.target.checked ? [{ ...DEFAULT_RANGE }] : [],
                    )
                  }
                  className="h-4 w-4 accent-signal"
                />
                {day}
              </label>

              {!open ? (
                <p className="pt-2 text-small text-muted">Closed</p>
              ) : (
                <div className="flex min-w-0 flex-col gap-2">
                  {ranges.map((range, index) => (
                    <div
                      key={index}
                      className="flex flex-wrap items-center gap-2"
                    >
                      <TimeInput
                        label={`${day} opens`}
                        value={range.opens}
                        onChange={(opens) =>
                          edit(weekday, (current) =>
                            current.map((r, i) =>
                              i === index ? { ...r, opens } : r,
                            ),
                          )
                        }
                      />
                      <span className="text-small text-muted">to</span>
                      <TimeInput
                        label={`${day} closes`}
                        value={range.closes}
                        onChange={(closes) =>
                          edit(weekday, (current) =>
                            current.map((r, i) =>
                              i === index ? { ...r, closes } : r,
                            ),
                          )
                        }
                      />
                      {ranges.length > 1 && (
                        <button
                          type="button"
                          aria-label={`Remove this ${day} time`}
                          onClick={() =>
                            edit(weekday, (current) =>
                              current.filter((_, i) => i !== index),
                            )
                          }
                          className="inline-flex h-9 w-9 items-center justify-center rounded-field text-muted transition-colors hover:bg-soft hover:text-ink"
                        >
                          <Icon name="x" size={16} />
                        </button>
                      )}
                      {/* On the last row rather than under the stack: seven
                          days of a full-width button below each one is a lot
                          of vertical weight for an action most sellers use
                          once, and the space beside the times is empty. */}
                      {index === ranges.length - 1 && (
                        <QuietButton
                          className="h-9 px-2"
                          onClick={() =>
                            edit(weekday, (current) => [
                              ...current,
                              { ...DEFAULT_RANGE },
                            ])
                          }
                        >
                          <Icon name="plus" size={14} strokeWidth={2.4} />
                          Another time
                        </QuietButton>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          );
        })}
      </div>

      <p className="text-micro text-muted">
        Two times on one day covers a lunch and a dinner service. A night that
        runs past midnight — 18:00 to 02:00 — is saved as the evening and the
        small hours of the next day, which is the same thing written twice.
      </p>

      {error && <Notice tone="error">{error}</Notice>}
      {notice && <Notice tone="success">{notice}</Notice>}

      <div className="flex flex-wrap items-center gap-2">
        {dirty ? (
          <>
            <Button onClick={save} busy={saving}>
              Save hours
            </Button>
            <QuietButton
              disabled={saving}
              onClick={() => {
                setDays(toDays(store.hours));
                setEnabled(store.hours_enabled);
                setError(null);
                setNotice(null);
              }}
            >
              Undo changes
            </QuietButton>
          </>
        ) : (
          // See the profile form above: a permanently disabled "Saved" button
          // is a status word wearing a button's clothes.
          <p className="inline-flex items-center gap-2 py-3 text-small font-semibold text-muted">
            <Icon
              name="check"
              size={15}
              strokeWidth={2.4}
              className="text-slate"
            />
            All hours saved
          </p>
        )}
        {/* Only when there is something to pause: offering "pause" to a store
            the schedule already has shut is an action with no effect. */}
        {store.is_open && (paused || store.is_open_now) && (
          <QuietButton
            className="sm:ml-auto"
            busy={pausing}
            onClick={togglePause}
            disabled={!paused && !store.hours_enabled}
            title={
              !paused && !store.hours_enabled
                ? "Switch on your hours first — a pause ends at the next opening."
                : undefined
            }
          >
            {paused ? "Open again now" : "Pause until next opening"}
          </QuietButton>
        )}
      </div>
    </div>
  );
}

/** Where the store stands right now, in the seller's words rather than the
 *  data's: the answer to "am I taking orders?" and "what happens next?". */
function StatusLine({ store }: { store: Store }) {
  if (!store.is_open) {
    return (
      <p className="text-small text-muted">
        Your store is closed to customers. Open it above and these hours take
        over from there.
      </p>
    );
  }
  if (store.closed_until) {
    return (
      <p className="text-small text-secondary">
        Paused — back {whenLabel(store.closed_until)}.
      </p>
    );
  }
  if (store.is_open_now) {
    return (
      <p className="inline-flex items-center gap-1.5 text-small text-secondary">
        <Icon name="check" size={14} strokeWidth={2.4} className="text-signal" />
        Open now
        {store.closes_next ? ` — closing ${whenLabel(store.closes_next)}.` : "."}
      </p>
    );
  }
  return (
    <p className="text-small text-secondary">
      Closed right now
      {store.opens_next ? ` — opens ${whenLabel(store.opens_next)}.` : "."}
    </p>
  );
}

function TimeInput({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <input
      type="time"
      aria-label={label}
      value={value}
      onChange={(event) => onChange(event.target.value)}
      className="h-11 rounded-field border border-border bg-surface px-3 text-body text-ink transition-colors duration-150 hover:border-slate focus:border-signal focus:outline-none focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
    />
  );
}
