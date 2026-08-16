"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Button,
  Field,
  formatWhen,
  Notice,
  QuietButton,
  SectionTitle,
  Select,
  TextArea,
} from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import { ImageUploadField } from "@/components/seller/image-upload-field";
import { LocationField, type StoreLocation } from "@/components/seller/location-field";
import { OpeningHoursEditor } from "@/components/seller/opening-hours-editor";
import {
  ApiError,
  sellerApi,
  storeBannerUrl,
  storeLogoUrl,
  STORE_CATEGORIES,
  type Store,
  type StoreCategory,
} from "@/lib/seller-api";

const CATEGORY_OPTIONS: readonly { value: StoreCategory | ""; label: string }[] = [
  { value: "", label: "Uncategorised" },
  ...STORE_CATEGORIES.map((c) => ({
    value: c,
    label: c.charAt(0).toUpperCase() + c.slice(1),
  })),
];

/* ------------------------------------------------------------------ draft --- */

type Draft = {
  name: string;
  description: string;
  category: StoreCategory | "";
  location: StoreLocation | null;
};

function draftFromStore(store: Store): Draft {
  return {
    name: store.name,
    description: store.description ?? "",
    category: store.category ?? "",
    location:
      store.address !== null && store.lat !== null && store.lng !== null
        ? { address: store.address, lat: store.lat, lng: store.lng }
        : null,
  };
}

function same(a: Draft, b: Draft): boolean {
  return (
    a.name.trim() === b.name.trim() &&
    a.description.trim() === b.description.trim() &&
    a.category === b.category &&
    a.location?.address === b.location?.address &&
    a.location?.lat === b.location?.lat &&
    a.location?.lng === b.location?.lng
  );
}

const draftKey = (storeId: string) => `soma.seller.store-draft.${storeId}`;

function readDraft(storeId: string): Draft | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.sessionStorage.getItem(draftKey(storeId));
    return raw === null ? null : (JSON.parse(raw) as Draft);
  } catch {
    return null;
  }
}

/* ------------------------------------------------------------------ panel --- */

/**
 * The store profile, and the switch that decides whether it trades.
 *
 * The panel is arranged around the goal rather than around the data: what a
 * seller wants from this screen is *to be open*, so the path to open sits at
 * the top and the form that fills it in sits underneath. Until the store can
 * open, that top block is the whole checklist — all three conditions at once,
 * ticked or not — because discovering them one at a time is how a five-minute
 * setup becomes three separate visits.
 *
 * Two rules hold the state together:
 *
 *  - **One source of truth for "can I open?"** {@link blockers} produces the
 *    list, and the button's disabled state, its `aria-describedby`, and every
 *    line of copy about opening are read off it. Deriving them separately is
 *    how the panel came to say "Saved. You can open for orders now." beside a
 *    dead button on an unconfirmed account.
 *  - **Two states, two vocabularies.** `is_open` is the switch the seller
 *    flipped; `is_open_now` is whether an order can actually land, which the
 *    opening hours and any pause also decide. The switch is *open / closed*
 *    ("Open for orders", "Close store"); the moment is *taking orders / not*.
 *    Spending the word "open" on both is what had a green block reading
 *    "You're open" beside a header chip reading "Closed" — so the green, the
 *    chip and {@link TradingLine} all read the moment, and nothing on this
 *    panel says "you're open" bare.
 *  - **Typing is never lost.** The form is a draft in `sessionStorage`, not
 *    component state, so switching to Orders and back — which unmounts this
 *    panel — returns the seller to what they wrote. They are on a phone,
 *    outdoors, and the order queue is one tab away by design.
 */
export function StorePanel({
  token,
  store,
  emailVerified,
  onChanged,
  onAuthError,
}: {
  token: string;
  store: Store;
  /** Opening to customers waits on a confirmed address; everything else on
   *  this panel — name, description, pickup point — does not. */
  emailVerified: boolean;
  onChanged: (store: Store) => void;
  onAuthError: () => void;
}) {
  const saved = useMemo(() => draftFromStore(store), [store]);

  const [draft, setDraft] = useState<Draft>(
    () => readDraft(store.id) ?? draftFromStore(store),
  );
  // Whether this mount picked up work in progress rather than the server's
  // copy. Worth one sentence — silently restoring text the seller doesn't
  // remember leaving is its own kind of surprise.
  const [restored, setRestored] = useState(() => {
    const stored = readDraft(store.id);
    return stored !== null && !same(stored, draftFromStore(store));
  });

  const [error, setError] = useState<string | null>(null);
  // Kept apart from the form's error so a failed "open" reports itself in the
  // block the seller pressed, not underneath the address field.
  const [openError, setOpenError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [toggling, setToggling] = useState(false);
  const [confirmingClose, setConfirmingClose] = useState(false);
  const [justOpened, setJustOpened] = useState(false);
  // Reported up by {@link OpeningHoursEditor}. The schedule is a second form
  // with its own Save, and `blockers` could not see it: a seller could write
  // out a week, leave it unsaved, scroll up and open the store — which trades
  // on the schedule the *server* holds, not the one they were looking at.
  const [hoursDirty, setHoursDirty] = useState(false);

  const dirty = !same(draft, saved);

  useEffect(() => {
    try {
      if (dirty) {
        window.sessionStorage.setItem(draftKey(store.id), JSON.stringify(draft));
      } else {
        window.sessionStorage.removeItem(draftKey(store.id));
        setRestored(false);
      }
    } catch {
      // A browser with storage switched off still gets a working form; it just
      // loses the draft on unmount, which is where this started.
    }
  }, [draft, dirty, store.id]);

  const patch = (change: Partial<Draft>) => {
    setNotice(null);
    setDraft((current) => ({ ...current, ...change }));
  };

  /* -- the one answer to "can I open?" ----------------------------------- */

  const steps = useMemo(
    () => [
      {
        id: "name",
        label: "Name your store",
        detail: "This is what customers see in the shop.",
        done: store.name.trim() !== "",
      },
      {
        id: "location",
        label: "Add your pickup location",
        detail: "Where a rider collects every order you take.",
        done: store.is_deliverable,
      },
      {
        id: "email",
        label: "Confirm your email address",
        detail: "Open the link we sent when you signed up.",
        done: emailVerified,
      },
    ],
    [store.name, store.is_deliverable, emailVerified],
  );

  const remaining = steps.filter((step) => !step.done);

  /** Everything standing between this store and taking orders, most immediate
   *  first. Empty means the button opens. Nothing else may decide this. */
  const blockers = useMemo(() => {
    const list = remaining.map((step) => step.label.toLowerCase());
    // Unsaved edits block *opening* but not closing: opening publishes what the
    // server has, so going live with edits still in the form would put the old
    // address in front of customers. Closing publishes nothing.
    //
    // Both forms on this panel, not just this one. Named apart rather than as
    // one "save your changes", because the two Saves are a screen from each
    // other and the seller has to be told which one they haven't pressed.
    if (hoursDirty) list.unshift("save your opening hours");
    if (dirty) list.unshift("save your store details");
    return list;
  }, [remaining, dirty, hoursDirty]);

  const canOpen = blockers.length === 0;
  const blockerId = "store-open-blockers";

  const locationMoved =
    draft.location?.lat !== saved.location?.lat ||
    draft.location?.lng !== saved.location?.lng;

  function handle(caught: unknown, fallback: string) {
    if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
    else setError(caught instanceof ApiError ? caught.message : fallback);
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);

    if (draft.name.trim() === "") {
      setError("Your store needs a name — it's what customers see in the shop.");
      return;
    }

    setSaving(true);
    try {
      const updated = await sellerApi.updateStore(token, {
        name: draft.name.trim(),
        description:
          draft.description.trim() === "" ? null : draft.description.trim(),
        category: draft.category === "" ? null : draft.category,
        address: draft.location?.address ?? null,
        lat: draft.location?.lat ?? null,
        lng: draft.location?.lng ?? null,
      });
      onChanged(updated);
      setDraft(draftFromStore(updated));
      setNotice(savedMessage(updated, emailVerified));
    } catch (caught) {
      handle(caught, "Couldn't save your changes. Try again.");
    } finally {
      setSaving(false);
    }
  }

  async function toggleOpen() {
    setError(null);
    setOpenError(null);
    setNotice(null);
    setToggling(true);
    try {
      const updated = await sellerApi.updateStore(token, {
        is_open: !store.is_open,
      });
      onChanged(updated);
      setConfirmingClose(false);
      // Keyed to the moment, not the switch: the wipe marks "customers can
      // order from you now", which is what the tint it paints means. Opening a
      // store outside its own hours changes the switch and nothing else, and
      // celebrating that would be the panel's old habit of congratulating the
      // seller for something that hasn't happened.
      setJustOpened(updated.is_open_now && !store.is_open_now);
      // No success notice: the block this button sits in *is* the answer, and
      // it rewrites itself. Saying it a second time two inches lower is how
      // the open state came to state the same sentence three times on one
      // screen. {@link TradingLine} is a live region, so the change is still
      // announced — once.
    } catch (caught) {
      setOpenError(
        caught instanceof ApiError && caught.isUnauthorized
          ? null
          : caught instanceof ApiError
            ? caught.message
            : "Couldn't change whether you're open. Try again.",
      );
      if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
    } finally {
      setToggling(false);
    }
  }

  return (
    <div className="flex flex-col gap-8">
      {/* --- the goal, and what is left before it ------------------------- */}
      <section aria-labelledby="store-trading" className="scroll-mt-24">
        <SectionTitle
          id="store-trading"
          hint={
            remaining.length > 0
              ? "Three things, then customers can order from you."
              : undefined
          }
        >
          {/* Once the store is open the heading reads the *moment*, same as the
              header chip and the line below it — a section titled "Taking
              orders" above a block explaining that you aren't is the same
              contradiction one size smaller. While it's closed the heading is
              the goal instead, because the button under it is the way there. */}
          {remaining.length > 0
            ? "Before you open"
            : !store.is_open
              ? "Open for orders"
              : store.is_open_now
                ? "Taking orders"
                : "Not taking orders"}
        </SectionTitle>

        {/* Signal Tint means go/active/live, so it follows `is_open_now` — a
            store the schedule has shut is not live, whatever the switch says.
            Keyed to the same fact, so the block remounts when it changes. */}
        <div
          key={store.is_open_now ? "trading" : "not-trading"}
          className={`relative mt-3 overflow-hidden rounded-card border p-5 ${
            store.is_open_now
              ? "border-tint-border bg-tint"
              : "border-border bg-surface"
          }`}
        >
          {/* The tint arrives across the block on the tap that opens the
              store — the one moment on this panel worth marking. It animates a
              colour the block keeps, so a reduced-motion or headless render
              simply shows it already there. */}
          {justOpened && store.is_open_now && (
            <span
              aria-hidden="true"
              className="tint-wipe pointer-events-none absolute inset-0 bg-tint"
            />
          )}

          <div className="relative flex flex-col gap-5">
            {remaining.length > 0 ? (
              <ol className="flex flex-col gap-4">
                {steps.map((step, index) => (
                  <li key={step.id} className="flex items-start gap-3">
                    <span
                      className={`grid h-7 w-7 flex-none place-items-center rounded-full text-micro font-bold ${
                        step.done
                          ? "bg-tint text-tint-ink"
                          : "border border-border text-muted"
                      }`}
                    >
                      {step.done ? (
                        <>
                          <Icon name="check" size={15} strokeWidth={2.6} />
                          <span className="sr-only">Done:</span>
                        </>
                      ) : (
                        index + 1
                      )}
                    </span>
                    <span className="min-w-0">
                      <span
                        className={`block text-small ${
                          step.done
                            ? "font-semibold text-secondary"
                            : "font-bold text-ink"
                        }`}
                      >
                        {step.label}
                      </span>
                      <span className="mt-0.5 block text-micro text-muted">
                        {step.detail}
                      </span>
                    </span>
                  </li>
                ))}
              </ol>
            ) : (
              // Live, so flipping open or closed is announced once, here,
              // rather than by a Notice repeating it further down the page.
              <div role="status">
                <TradingLine store={store} />
              </div>
            )}

            {openError && <Notice tone="error">{openError}</Notice>}

            <div className="flex flex-wrap items-center gap-2">
              {store.is_open ? (
                confirmingClose ? (
                  <>
                    <p className="w-full text-small text-secondary sm:w-auto sm:flex-1">
                      Close the store? Customers can&rsquo;t place new orders
                      until you open again. Orders already placed still need
                      finishing.
                      {(dirty || hoursDirty) &&
                        " Your unsaved changes stay where they are."}
                    </p>
                    <Button
                      type="button"
                      variant="danger"
                      busy={toggling}
                      onClick={toggleOpen}
                    >
                      Yes, close the store
                    </Button>
                    <QuietButton
                      disabled={toggling}
                      onClick={() => setConfirmingClose(false)}
                    >
                      Stay open
                    </QuietButton>
                  </>
                ) : (
                  <QuietButton onClick={() => setConfirmingClose(true)}>
                    Close store
                  </QuietButton>
                )
              ) : (
                <>
                  <Button
                    type="button"
                    busy={toggling}
                    disabled={!canOpen}
                    aria-describedby={canOpen ? undefined : blockerId}
                    onClick={toggleOpen}
                  >
                    Open for orders
                  </Button>
                  {/* The reason travels with the button, for the pointer and
                      for the accessibility tree alike. It used to be a 13px
                      line at the far right margin, associated with nothing. */}
                  {!canOpen && (
                    <p id={blockerId} className="text-micro text-muted">
                      {blockers.length === 1
                        ? `To open: ${blockers[0]}.`
                        : `To open: ${blockers.slice(0, -1).join(", ")} and ${blockers[blockers.length - 1]}.`}
                    </p>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* --- the details customers see ------------------------------------ */}
      <section aria-labelledby="store-details">
        <SectionTitle id="store-details" hint="How your store looks in the shop.">
          Store details
        </SectionTitle>

        <form onSubmit={save} className="mt-4 flex flex-col gap-6">
          {restored && dirty && (
            <Notice
              tone="info"
              action={
                <QuietButton
                  onClick={() => {
                    setDraft(saved);
                    setRestored(false);
                  }}
                >
                  Discard them
                </QuietButton>
              }
            >
              Picking up where you left off — these changes haven&rsquo;t been
              saved yet.
            </Notice>
          )}

          {/* A name and a category are short answers; a field the width of the
              page invites neither. */}
          <div className="max-w-md">
            <Field
              label="Store name"
              value={draft.name}
              onChange={(name) => patch({ name })}
              required
              maxLength={120}
              hint="Shown to customers browsing the shop."
            />
          </div>

          <TextArea
            label="Description"
            value={draft.description}
            onChange={(description) => patch({ description })}
            rows={3}
            maxLength={2000}
            placeholder="What you sell, your hours, anything customers should know."
          />

          <div className="max-w-md">
            <Select
              label="Category"
              hint="Helps customers find you in the shop and on the map."
              value={draft.category}
              options={CATEGORY_OPTIONS}
              onChange={(category) => patch({ category })}
            />
          </div>

          <LocationField
            value={draft.location}
            onChange={(location) => patch({ location })}
            disabled={saving || toggling}
          />

          {store.is_open && locationMoved && (
            <Notice tone="info" icon="alert">
              You&rsquo;re open, and this moves where riders collect. Orders
              already on their way keep the old pickup point; everything placed
              after you save comes here.
            </Notice>
          )}

          {error && <Notice tone="error">{error}</Notice>}
          {notice && <Notice tone="success">{notice}</Notice>}

          <div className="flex flex-wrap items-center gap-2 border-t border-divider pt-6">
            {dirty ? (
              <>
                <Button type="submit" busy={saving}>
                  Save changes
                </Button>
                <QuietButton
                  disabled={saving}
                  onClick={() => {
                    setDraft(saved);
                    setRestored(false);
                    setNotice(null);
                    setError(null);
                  }}
                >
                  Undo changes
                </QuietButton>
              </>
            ) : (
              // Not a disabled button. There is no action here, and a 48px
              // control that can never be pressed is a status word in a
              // button's clothes.
              <p className="inline-flex items-center gap-2 py-3 text-small font-semibold text-muted">
                <Icon
                  name="check"
                  size={15}
                  strokeWidth={2.4}
                  className="text-slate"
                />
                All changes saved
              </p>
            )}
          </div>
        </form>
      </section>

      {/* --- when the store trades ---------------------------------------- */}
      <section aria-labelledby="store-hours" className="border-t border-divider pt-8">
        <OpeningHoursEditor
          headingId="store-hours"
          token={token}
          store={store}
          onChanged={onChanged}
          onDirtyChange={setHoursDirty}
          onAuthError={onAuthError}
        />
      </section>

      {/* --- what it looks like ------------------------------------------- */}
      <section
        aria-labelledby="store-images"
        className="border-t border-divider pt-8"
      >
        <SectionTitle
          id="store-images"
          hint="Uploads here save straight away — there's no Save to press."
        >
          Store images
        </SectionTitle>

        <div className="mt-4 flex flex-col gap-6">
          <ImageUploadField
            label="Logo"
            hint="Square, at least 400×400. Shown next to your store name. JPG, PNG or WebP, up to 10 MB."
            currentUrl={store.logo_path ? storeLogoUrl(store.id) : null}
            onUpload={async (file) => {
              onChanged(await sellerApi.uploadStoreLogo(token, file));
            }}
            onRemove={async () => {
              onChanged(await sellerApi.deleteStoreLogo(token));
            }}
            onAuthError={onAuthError}
          />
          <ImageUploadField
            label="Banner"
            hint="Wide, around 1600×600. The cover image customers see at the top of your store. JPG, PNG or WebP, up to 10 MB."
            aspect="wide"
            currentUrl={store.banner_path ? storeBannerUrl(store.id) : null}
            onUpload={async (file) => {
              onChanged(await sellerApi.uploadStoreBanner(token, file));
            }}
            onRemove={async () => {
              onChanged(await sellerApi.deleteStoreBanner(token));
            }}
            onAuthError={onAuthError}
          />
        </div>
      </section>
    </div>
  );
}

/* ----------------------------------------------------------------- pieces --- */

/**
 * What a fully set-up store's top block says instead of the checklist.
 *
 * Every branch answers one question — *can a customer order from me right now,
 * and if not, when?* — and answers it in full. The second half used to be
 * missing: the block reported a state and left the seller to find `opens_next`
 * three sections lower, in the one place they had no reason to look while
 * reading the block that had just told them they were shut.
 */
function TradingLine({ store }: { store: Store }) {
  if (!store.is_open) {
    return (
      <p className="text-small text-secondary">
        Customers can&rsquo;t order from you while you&rsquo;re closed. Open
        whenever you&rsquo;re ready.
      </p>
    );
  }

  if (store.is_open_now) {
    return (
      <div>
        <p className="inline-flex items-center gap-2 text-small font-semibold text-tint-ink">
          <Icon
            name="check"
            size={16}
            strokeWidth={2.6}
            className="mark-in flex-none"
          />
          Customers can order from you right now.
        </p>
        {store.closes_next && (
          // Tint Ink rather than a neutral gray: the Darker-Hue Rule holds for
          // the quiet line on a tinted surface too.
          <p className="mt-1 text-micro text-tint-ink">
            You stop taking orders {formatWhen(store.closes_next)}.
          </p>
        )}
      </div>
    );
  }

  // Open, but not trading: paused, or outside the hours. Both are recoverable
  // and both have a time attached, so both say when.
  const resumes = store.opens_next ? formatWhen(store.opens_next) : null;

  return (
    <div>
      <p className="text-small font-semibold text-ink">
        {store.closed_until
          ? "You’re paused — customers can’t order right now."
          : "Your opening hours have you closed right now."}
      </p>
      <p className="mt-1 text-micro text-muted">
        {resumes !== null
          ? `You start taking orders again ${resumes}.`
          : "Nothing in your opening hours starts you again — check them below."}
      </p>
    </div>
  );
}

/**
 * What to say after a save, read off the same conditions the Open button uses.
 * Kept beside them on purpose: the two drifting apart is what produced a green
 * "you can open for orders now" next to a button that refused to.
 */
function savedMessage(updated: Store, emailVerified: boolean): string {
  const left = [
    updated.is_deliverable ? null : "add your pickup location",
    emailVerified ? null : "confirm your email",
  ].filter((item): item is string => item !== null);

  if (left.length > 0) {
    return `Saved. Before you can open, ${left.join(" and ")}.`;
  }
  return updated.is_open ? "Saved." : "Saved. You can open for orders now.";
}
