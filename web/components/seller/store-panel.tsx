"use client";

import { useMemo, useState } from "react";
import {
  Button,
  Field,
  Notice,
  QuietButton,
  Select,
  TextArea,
} from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import { ImageUploadField } from "@/components/seller/image-upload-field";
import { LocationField, type StoreLocation } from "@/components/seller/location-field";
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

/**
 * The store profile: its name, description and — the part that decides whether
 * the store can trade at all — the pickup location every order is collected
 * from. A store can only open for orders once that location is set
 * (`is_deliverable`).
 *
 * The page's goal is "open for orders", not "save changes", and the buttons say
 * so: whichever action actually moves the seller forward is the green one.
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
  const [name, setName] = useState(store.name);
  const [description, setDescription] = useState(store.description ?? "");
  const [category, setCategory] = useState<StoreCategory | "">(
    store.category ?? "",
  );
  const [location, setLocation] = useState<StoreLocation | null>(
    store.address !== null && store.lat !== null && store.lng !== null
      ? { address: store.address, lat: store.lat, lng: store.lng }
      : null,
  );
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [toggling, setToggling] = useState(false);

  const dirty = useMemo(
    () =>
      name.trim() !== store.name ||
      description.trim() !== (store.description ?? "") ||
      category !== (store.category ?? "") ||
      location?.address !== (store.address ?? undefined) ||
      location?.lat !== (store.lat ?? undefined) ||
      location?.lng !== (store.lng ?? undefined),
    [name, description, category, location, store],
  );

  // Saving the location is what makes a store deliverable, so the button that
  // opens it can only be the hero once there is nothing left to save — and not
  // while it would be refused outright for an unconfirmed address.
  const readyToOpen = store.is_deliverable && !dirty && emailVerified;

  function handle(caught: unknown, fallback: string) {
    if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
    else setError(caught instanceof ApiError ? caught.message : fallback);
  }

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);

    if (name.trim() === "") {
      setError("Your store needs a name — it's what customers see in the shop.");
      return;
    }

    setSaving(true);
    try {
      const updated = await sellerApi.updateStore(token, {
        name: name.trim(),
        description: description.trim() === "" ? null : description.trim(),
        category: category === "" ? null : category,
        address: location?.address ?? null,
        lat: location?.lat ?? null,
        lng: location?.lng ?? null,
      });
      onChanged(updated);
      setNotice(
        updated.is_deliverable && !store.is_deliverable
          ? "Saved. You can open for orders now."
          : "Saved.",
      );
    } catch (caught) {
      handle(caught, "Couldn't save your changes. Try again.");
    } finally {
      setSaving(false);
    }
  }

  async function toggleOpen() {
    setError(null);
    setNotice(null);
    setToggling(true);
    try {
      const updated = await sellerApi.updateStore(token, {
        is_open: !store.is_open,
      });
      onChanged(updated);
      setNotice(
        updated.is_open
          ? "You're open. Customers can order from you now."
          : "You're closed. Orders already placed still need finishing.",
      );
    } catch (caught) {
      handle(caught, "Couldn't change whether you're open. Try again.");
    } finally {
      setToggling(false);
    }
  }

  return (
    <div>
      {!store.is_deliverable && (
        <div className="mb-6">
          <Notice tone="info" icon="pin">
            One thing left: set the pickup location below and save it. That&rsquo;s
            where a rider collects every order, and you can open for business as
            soon as it&rsquo;s in.
          </Notice>
        </div>
      )}

      <form onSubmit={save} className="flex flex-col gap-6">
        <Field
          label="Store name"
          value={name}
          onChange={setName}
          required
          maxLength={120}
          hint="Shown to customers browsing the shop."
        />

        <TextArea
          label="Description"
          value={description}
          onChange={setDescription}
          rows={3}
          maxLength={2000}
          placeholder="What you sell, your hours, anything customers should know."
        />

        <Select
          label="Category"
          hint="Helps customers find you in the shop and on the map."
          value={category}
          options={CATEGORY_OPTIONS}
          onChange={setCategory}
        />

        <LocationField
          value={location}
          onChange={(picked) => {
            setLocation(picked);
            setNotice(null);
          }}
          disabled={saving || toggling}
        />

        {error && <Notice tone="error">{error}</Notice>}
        {notice && <Notice tone="success">{notice}</Notice>}

        <div className="flex flex-wrap items-center gap-2 border-t border-divider pt-6">
          <Button
            type="submit"
            variant={readyToOpen ? "secondary" : "primary"}
            busy={saving}
            disabled={!dirty}
          >
            {dirty ? "Save changes" : "Saved"}
          </Button>

          {store.is_open ? (
            <QuietButton busy={toggling} onClick={toggleOpen}>
              Close store
            </QuietButton>
          ) : (
            <Button
              type="button"
              variant={readyToOpen ? "primary" : "secondary"}
              busy={toggling}
              disabled={!store.is_deliverable || dirty || !emailVerified}
              onClick={toggleOpen}
            >
              Open for orders
            </Button>
          )}

          <p className="w-full text-micro text-muted sm:w-auto sm:flex-1 sm:text-right">
            {store.is_open ? (
              <span className="inline-flex items-center gap-1.5">
                <Icon
                  name="check"
                  size={14}
                  strokeWidth={2.4}
                  className="text-signal"
                />
                Customers can order from you now.
              </span>
            ) : dirty ? (
              "Save your changes first."
            ) : !store.is_deliverable ? (
              "Add a pickup location to open."
            ) : !emailVerified ? (
              "Confirm your email to open."
            ) : (
              "You're set up — open when you're ready to cook."
            )}
          </p>
        </div>
      </form>

      <div className="mt-8 flex flex-col gap-6 border-t border-divider pt-6">
        <p className="text-small font-bold tracking-[-0.01em] text-ink">
          Store images
        </p>
        <ImageUploadField
          label="Logo"
          hint="A square logo, shown next to your store name. JPG, PNG or WebP."
          currentUrl={store.logo_path ? storeLogoUrl(store.id) : null}
          onUpload={async (file) => {
            onChanged(await sellerApi.uploadStoreLogo(token, file));
          }}
          onAuthError={onAuthError}
        />
        <ImageUploadField
          label="Banner"
          hint="A wide cover image at the top of your store. JPG, PNG or WebP."
          aspect="wide"
          currentUrl={store.banner_path ? storeBannerUrl(store.id) : null}
          onUpload={async (file) => {
            onChanged(await sellerApi.uploadStoreBanner(token, file));
          }}
          onAuthError={onAuthError}
        />
      </div>
    </div>
  );
}
