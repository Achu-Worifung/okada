"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Button,
  formatWhen,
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

/**
 * One row of the editor: a stretch of a day, holding exactly the `HH:MM` the
 * API speaks — including `24:00`, which an `<input type="time">` cannot say.
 *
 * The model used to be flattened to what the input could display, which cost
 * the distinction between the two midnights: a day closing at `24:00` and one
 * opening at `00:00` both became `00:00`, so an all-day window round-tripped
 * as a zero-length one. The raw value lives here and {@link TimeInput} does the
 * flattening at the last moment, for display only — a `24:00` the seller never
 * touches goes back to the server as `24:00`.
 */
type Range = { opens: string; closes: string };

/** Midnight at the *end* of a day is `24:00` to the API and `00:00` to a time
 *  input. They mean the same instant; only the input can't say so. */
function toInput(time: string): string {
  return time === "24:00" ? "00:00" : time;
}

/** A day the store never closes. The one window a time input can't be typed
 *  into, so the row offers it as a state instead of a pair of times. */
const ALL_DAY: Range = { opens: "00:00", closes: "24:00" };

function isAllDay(ranges: Range[]): boolean {
  const only = ranges.length === 1 ? ranges[0] : null;
  return only !== null && only.opens === ALL_DAY.opens && only.closes === ALL_DAY.closes;
}

function toDays(hours: OpeningHours[]): Range[][] {
  const days: Range[][] = DAYS.map(() => []);
  // The type says this is an array; it came from JSON, so the type is a wish.
  // `asStore` in the API client is what makes it true — this is the guard at
  // the crash site, because throwing here throws inside a `useState`
  // initialiser and takes the whole tab down with it.
  for (const window of hours ?? []) {
    days[window.weekday]?.push({
      opens: window.opens_at,
      closes: window.closes_at,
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

const DEFAULT_RANGE: Range = { opens: "09:00", closes: "17:00" };

/** Monday to Saturday, nine to five: the shape most stores start from, offered
 *  as one tap so a first run isn't seven blank rows and a guess. */
const STANDARD_WEEK: Range[][] = DAYS.map((_, weekday) =>
  weekday <= 5 ? [{ ...DEFAULT_RANGE }] : [],
);

/* ------------------------------------------------------------------ draft --- */

const draftKey = (storeId: string) => `soma.seller.hours-draft.${storeId}`;

type HoursDraft = { days: Range[][]; enabled: boolean };

/**
 * A draft is JSON this browser wrote, which makes it exactly as trustworthy as
 * JSON anything else wrote: a build from last week, an interrupted write, or a
 * devtools edit all deserialize into the `HoursDraft` the cast claims.
 *
 * The grid indexes `days[weekday]` seven times a render, so a draft one day
 * short — or holding nulls where rows should be — throws inside a `useState`
 * initialiser and takes the whole tab down. That is the exact failure the draft
 * exists to prevent, so it is checked rather than asserted; an unreadable draft
 * is simply no draft, and the seller gets the server's copy.
 */
function readDraft(storeId: string): HoursDraft | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(draftKey(storeId));
    if (raw === null) return null;
    const parsed: unknown = JSON.parse(raw);
    return isHoursDraft(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function isHoursDraft(value: unknown): value is HoursDraft {
  if (typeof value !== "object" || value === null) return false;
  const draft = value as Partial<HoursDraft>;
  return (
    typeof draft.enabled === "boolean" &&
    Array.isArray(draft.days) &&
    draft.days.length === DAYS.length &&
    draft.days.every(
      (ranges) =>
        Array.isArray(ranges) &&
        ranges.every(
          (range) =>
            typeof range?.opens === "string" &&
            typeof range?.closes === "string",
        ),
    )
  );
}

/** Whether a restored draft holds work the server hasn't got. */
function differsFrom(draft: HoursDraft, store: Store): boolean {
  return (
    draft.enabled !== store.hours_enabled ||
    JSON.stringify(fromDays(draft.days)) !==
      JSON.stringify(fromDays(toDays(store.hours)))
  );
}

/* --------------------------------------------------------------- validity --- */

/**
 * What's wrong with one row, if anything.
 *
 * Derived from the draft rather than recorded when Save was pressed, because
 * this panel is unmounted every time the seller glances at their orders: an
 * error held in state disappeared on the way out while the row that earned it
 * came back untouched, so the seller returned to a schedule the server would
 * refuse and nothing on screen saying so.
 */
type Problem = "missing" | "empty";

function problemFor(range: Range): Problem | null {
  // A native time input can be cleared, and an empty string is neither a time
  // nor "the same moment" — it reaches the API as `""` and comes back a 422.
  if (range.opens === "" || range.closes === "") return "missing";
  if (range.opens === range.closes) return "empty";
  return null;
}

const PROBLEM_HINT: Record<Problem, string> = {
  missing: "Both times are needed — fill in the empty one.",
  empty: "A time can't start and end at the same moment.",
};

function problemMessage(day: string, problem: Problem): string {
  return problem === "missing"
    ? `${day} is missing a time. Fill in both, or untick ${day} if you're closed that day.`
    : `${day} has a time that starts and ends at the same moment. Give it an end time, or untick ${day} if you're closed that day.`;
}

/* ----------------------------------------------------------------- editor --- */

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
 * *when* an open store trades, not *whether* it does. Two rules keep the two
 * halves honest with each other:
 *
 *  - **A schedule that isn't in force says so, next to the rows.** "Follow
 *    these hours" used to be a checkbox at the far right of the section header
 *    and nothing else; a seller could fill in a week, save it, and be told in
 *    green that they were "back to opening and closing by hand".
 *  - **Unsaved work is reported upward.** {@link StorePanel} refuses to open
 *    the store while this editor is dirty, which it can only do if it's told.
 */
export function OpeningHoursEditor({
  headingId,
  token,
  store,
  onChanged,
  onDirtyChange,
  onAuthError,
}: {
  headingId?: string;
  token: string;
  store: Store;
  onChanged: (store: Store) => void;
  /** Reported upward on every change so the panel's "Open for orders" button
   *  can refuse while a week sits unsaved. Opening publishes what the *server*
   *  has, and this editor's dirty state was the one thing that decision
   *  couldn't see. Must be referentially stable — a `setState` setter is. */
  onDirtyChange?: (dirty: boolean) => void;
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
  // Whether this mount picked up work in progress rather than the server's
  // copy. The profile form above has said so since the drafts shipped; this
  // one restored in silence, which is how a seller came back to a rejected row
  // they had no memory of leaving.
  const [restored, setRestored] = useState(() => {
    const stored = readDraft(store.id);
    return stored !== null && differsFrom(stored, store);
  });
  const [saving, setSaving] = useState(false);
  const [pausing, setPausing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Carries its own tone, because not every successful save is good news:
  // writing out a week with "Follow these hours" switched off saves fine and
  // does nothing, and dressing that as a green tick is how the seller left
  // this screen believing their store would open in the morning.
  const [notice, setNotice] = useState<{
    tone: "success" | "info";
    text: string;
  } | null>(null);

  const saved = useMemo(() => toDays(store.hours), [store.hours]);
  const dirty =
    enabled !== store.hours_enabled ||
    JSON.stringify(fromDays(days)) !== JSON.stringify(fromDays(saved));
  const paused = store.closed_until !== null;

  /** The first row the API would refuse, as `[weekday, problem]`. Recomputed
   *  from the draft every render, so it cannot go stale or get left behind by
   *  an unmount. */
  const firstProblem = useMemo((): [number, Problem] | null => {
    for (const [weekday, ranges] of days.entries()) {
      for (const range of ranges) {
        const problem = problemFor(range);
        if (problem !== null) return [weekday, problem];
      }
    }
    return null;
  }, [days]);

  useEffect(() => {
    try {
      if (dirty) {
        window.sessionStorage.setItem(
          draftKey(store.id),
          JSON.stringify({ days, enabled }),
        );
      } else {
        window.sessionStorage.removeItem(draftKey(store.id));
        setRestored(false);
      }
    } catch {
      // Storage off: the editor still works, it just forgets on unmount.
    }
  }, [days, enabled, dirty, store.id]);

  useEffect(() => {
    onDirtyChange?.(dirty);
  }, [dirty, onDirtyChange]);

  const filled = days.filter((ranges) => ranges.length > 0).length;
  /** The only day with times in it, if exactly one has any. The moment a
   *  seller has written their first row and is looking at six more to fill. */
  const soleDay = filled === 1 ? days.findIndex((r) => r.length > 0) : -1;

  /** One tap from nothing to a week worth editing, and switched on — a seller
   *  reaching for a starting point is asking for the store to run on hours, and
   *  leaving the switch for them to find afterwards is how the schedule that
   *  does nothing gets saved. Visible in the checkbox above, undoable below. */
  function useStandardWeek() {
    setDays(STANDARD_WEEK.map((ranges) => ranges.map((r) => ({ ...r }))));
    setEnabled(true);
    setError(null);
    setNotice(null);
  }

  function copyToEveryDay(weekday: number) {
    setError(null);
    setNotice(null);
    setDays((current) =>
      current.map(() => (current[weekday] ?? []).map((r) => ({ ...r }))),
    );
  }

  /** Back to the server's copy — shared by Undo and by the restore notice's
   *  Discard, because they are the same action reached from two places. */
  function revert() {
    setDays(toDays(store.hours));
    setEnabled(store.hours_enabled);
    setRestored(false);
    setError(null);
    setNotice(null);
  }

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

    // Which state the schedule is coming *from*, captured before `onChanged`
    // moves it: "you're back to opening by hand" is only true for a seller who
    // was on a schedule, and it was being said to sellers who never had one.
    const wasEnabled = store.hours_enabled;

    const hours = fromDays(days);
    // Named by day, because the error used to send the seller hunting down
    // seven rows for the one that was wrong. The row itself is marked too —
    // this string is the announcement, `firstProblem` is the mark.
    if (firstProblem !== null) {
      const [weekday, problem] = firstProblem;
      setError(problemMessage(DAYS[weekday], problem));
      return;
    }
    if (enabled && hours.length === 0) {
      setError(
        "Tick the days you're open and give them times first. An empty schedule would keep your store shut to customers for good.",
      );
      return;
    }

    // A window that ends at or before it starts runs past midnight, and the
    // server stores it as two rows either side of the join. That rewrite lands
    // in the grid a second later and used to be explained only by a paragraph
    // under it — read, if at all, before the thing it explains had happened.
    const split = hours.some((window) => window.closes_at <= window.opens_at);

    setSaving(true);
    try {
      const updated = await sellerApi.updateStore(token, {
        hours,
        hours_enabled: enabled,
      });
      onChanged(updated);
      setDays(toDays(updated.hours));
      setNotice(hoursSavedMessage(updated, wasEnabled, split));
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
      setNotice({
        tone: "success",
        text: updated.closed_until
          ? `Paused. You start taking orders again ${formatWhen(updated.closed_until)} — nothing to remember.`
          : updated.is_open_now
            ? "You're taking orders again."
            : "Pause cleared. Your opening hours decide from here.",
      });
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
        hint="Write down when you trade and your store starts and stops taking orders on its own."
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

      {restored && dirty && (
        <Notice
          tone="info"
          action={<QuietButton onClick={revert}>Discard them</QuietButton>}
        >
          Picking up where you left off — these hours haven&rsquo;t been saved
          yet.
        </Notice>
      )}

      {/* Governs the grid from beside the grid. The switch itself lives in the
          section header, a full column away on desktop, and a seller filling in
          seven rows has no reason to look back up at it — so the rows say for
          themselves whether they mean anything, and carry the switch with them.
          Suppressed while the section is dirty and unticked: the seller is
          mid-decision, and a standing warning about a box they are about to
          tick is noise. Suppressed on a blank schedule too — the first-run
          block below already says the store opens and closes by hand, and two
          grey panels making the same point is how a section stops being read
          at all. */}
      {!enabled && !dirty && filled > 0 && (
        <Notice
          tone="info"
          action={
            <QuietButton
              onClick={() => {
                setEnabled(true);
                setNotice(null);
                setError(null);
              }}
            >
              Follow these hours
            </QuietButton>
          }
        >
          These hours aren&rsquo;t in force — you open and close by hand, and
          the times below are just notes.
        </Notice>
      )}

      {/* Seven rows reading "Closed" look identical whether the seller has
          never touched this section or has deliberately shut every day, and
          they offer nothing to start from. A first run gets a real week for one
          tap, which is then edited rather than composed. */}
      {filled === 0 && (
        <Notice
          tone="info"
          action={
            <QuietButton onClick={useStandardWeek}>
              Use Mon&ndash;Sat, 9&ndash;5
            </QuietButton>
          }
        >
          Nothing written down yet, so your store stays open until you close it
          by hand. Most stores start with Monday to Saturday, 09:00 to 17:00 —
          take that, hand the store over to it, and change what&rsquo;s
          different.
        </Notice>
      )}

      <div className="flex flex-col divide-y divide-divider border-y border-divider">
        {DAYS.map((day, weekday) => {
          // `?? []` rather than an index: `days` is seven long by construction
          // and by draft validation, and a crash here is a white tab.
          const ranges = days[weekday] ?? [];
          const open = ranges.length > 0;
          const allDay = isAllDay(ranges);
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
              ) : allDay ? (
                // Its own state, not a pair of time inputs. "Open all day" is
                // 00:00–24:00, and `<input type="time">` tops out at 23:59 —
                // so the one window a 24-hour shop needs was the one window
                // this editor could not be told about. Shown as a sentence
                // because two inputs both reading 12:00 AM is not one.
                <div className="flex flex-wrap items-center gap-2 pt-1.5">
                  <span className="text-small font-semibold text-ink">
                    Open all day
                  </span>
                  <QuietButton
                    onClick={() =>
                      edit(weekday, () => [{ ...DEFAULT_RANGE }])
                    }
                  >
                    Set times instead
                  </QuietButton>
                </div>
              ) : (
                <div className="flex min-w-0 flex-col gap-2">
                  {ranges.map((range, index) => {
                    const problem = problemFor(range);
                    const hintId = `hours-${weekday}-${index}-problem`;
                    return (
                    <div key={index} className="flex flex-col gap-1">
                    <div
                      className="flex flex-wrap items-center gap-2"
                    >
                      <TimeInput
                        label={`${day} opens`}
                        value={range.opens}
                        // A missing time is the empty field's fault; a
                        // zero-length one belongs to the pair, and either end
                        // can fix it. Marking the field the seller filled in
                        // correctly is how a red border stops meaning anything.
                        invalid={
                          problem === "empty" ||
                          (problem === "missing" && range.opens === "")
                        }
                        describedBy={problem !== null ? hintId : undefined}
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
                        invalid={
                          problem === "empty" ||
                          (problem === "missing" && range.closes === "")
                        }
                        describedBy={problem !== null ? hintId : undefined}
                        onChange={(closes) =>
                          edit(weekday, (current) =>
                            current.map((r, i) =>
                              i === index ? { ...r, closes } : r,
                            ),
                          )
                        }
                      />
                      {/* The input can only render `24:00` as 12:00 AM, which
                          reads as the *start* of the day — so a night ending at
                          midnight looks like a window running backwards. The
                          word says which midnight it is. */}
                      {range.closes === "24:00" && (
                        <span className="text-micro text-muted">midnight</span>
                      )}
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
                        <>
                          <QuietButton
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
                          {/* Only where it means something: a day already
                              split into a lunch and a dinner service isn't a
                              day that never closes. */}
                          {ranges.length === 1 && (
                            <QuietButton
                              onClick={() => edit(weekday, () => [{ ...ALL_DAY }])}
                            >
                              All day
                            </QuietButton>
                          )}
                        </>
                      )}
                    </div>
                    {problem !== null && (
                      // Beside the row it belongs to, not only in the summary
                      // at the foot of the section: on a phone the two are a
                      // screen apart, and "one of your times" was the seller's
                      // only clue as to which.
                      <p
                        id={hintId}
                        className="text-micro font-semibold text-danger"
                      >
                        {PROBLEM_HINT[problem]}
                      </p>
                    )}
                    </div>
                    );
                  })}

                  {/* The moment a seller has written their first day and is
                      looking at six more to fill. Offered only then: once a
                      second day has its own times they are customising, and an
                      action that would overwrite the lot is a trap. */}
                  {soleDay === weekday && (
                    <div>
                      <QuietButton
                        className="-ml-3.5"
                        onClick={() => copyToEveryDay(weekday)}
                      >
                        <Icon name="copy" size={14} strokeWidth={2.2} />
                        Copy {day} to every day
                      </QuietButton>
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* One line now, not four. The overnight rewrite moved to a notice after
          the save that performs it — an explanation of a surprise reads better
          attached to the surprise than parked below the grid hoping to be read
          first. What's left is the one thing the grid doesn't show you: that a
          day can hold more than one stretch. */}
      <p className="max-w-prose text-micro text-muted">
        Two times on one day covers a lunch and a dinner service.
      </p>

      {error && <Notice tone="error">{error}</Notice>}
      {notice && <Notice tone={notice.tone}>{notice.text}</Notice>}

      <div className="flex flex-wrap items-center gap-2">
        {dirty ? (
          <>
            <Button onClick={save} busy={saving}>
              Save hours
            </Button>
            <QuietButton disabled={saving} onClick={revert}>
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

/**
 * Where the store stands right now, in the seller's words rather than the
 * data's: the answer to "am I taking orders?" and "what happens next?".
 *
 * Same vocabulary as the block at the top of the panel — *taking orders* is
 * the moment, *open / closed* is the switch — because these two lines describe
 * the same store two screens apart, and a seller who scrolls between them
 * should not have to work out whether they mean the same thing.
 */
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
        Paused
        {store.opens_next
          ? ` — you start taking orders again ${formatWhen(store.opens_next)}.`
          : "."}
      </p>
    );
  }
  if (store.is_open_now) {
    return (
      <p className="inline-flex items-center gap-1.5 text-small text-secondary">
        <Icon name="check" size={14} strokeWidth={2.4} className="text-signal" />
        Taking orders now
        {store.closes_next
          ? ` — you stop ${formatWhen(store.closes_next)}.`
          : "."}
      </p>
    );
  }
  return (
    <p className="text-small text-secondary">
      Not taking orders right now
      {store.opens_next
        ? ` — you start again ${formatWhen(store.opens_next)}.`
        : "."}
    </p>
  );
}

/**
 * What to say after saving a schedule, read off where the switch was *before*
 * the save rather than only where it landed.
 *
 * The case this exists for is the quiet one: a seller fills in a whole week
 * with "Follow these hours" still unticked, saves, and is told — in green —
 * "You're back to opening and closing by hand", which is a sentence about
 * reverting something they never turned on. They leave believing the store
 * opens at nine tomorrow, and nothing will happen.
 */
function hoursSavedMessage(
  updated: Store,
  wasEnabled: boolean,
  split: boolean,
): { tone: "success" | "info"; text: string } {
  // Appended rather than shown alone: the seller pressed Save to learn whether
  // it saved, and the rewrite is the second thing they need to know, not the
  // first. It rides on whichever answer the save itself produced.
  const overnight = split
    ? " Your night that runs past midnight is now two rows — the evening on one day, the small hours on the next."
    : "";

  if (updated.hours_enabled) {
    return {
      tone: "success",
      text: `Saved. Your opening hours decide when you take orders from now on.${overnight}`,
    };
  }
  if (wasEnabled) {
    return {
      tone: "success",
      text: `Saved. You're back to opening and closing by hand.${overnight}`,
    };
  }
  if (updated.hours.length > 0) {
    return {
      tone: "info",
      text: `Saved — but your store won't follow these yet. Tick “Follow these hours” above and they'll start and stop your orders for you.${overnight}`,
    };
  }
  return { tone: "success", text: "Saved." };
}

function TimeInput({
  label,
  value,
  invalid = false,
  describedBy,
  onChange,
}: {
  label: string;
  value: string;
  /** Marks the field the API would refuse. Paired with a message beside the
   *  row — the red border is the pointer, never the explanation. */
  invalid?: boolean;
  describedBy?: string;
  onChange: (value: string) => void;
}) {
  return (
    <input
      type="time"
      aria-label={label}
      aria-invalid={invalid || undefined}
      aria-describedby={describedBy}
      // The only place `24:00` is flattened, and only for display: the model
      // keeps the API's own string so an untouched end-of-day round-trips
      // exactly. Editing the field replaces it with whatever the seller picked,
      // which is what they meant.
      value={toInput(value)}
      onChange={(event) => onChange(event.target.value)}
      className={`h-11 rounded-field border bg-surface px-3 text-body text-ink transition-colors duration-150 focus:outline-none focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2 ${
        invalid
          ? "border-danger hover:border-danger focus:border-danger"
          : "border-border hover:border-slate focus:border-signal"
      }`}
    />
  );
}
