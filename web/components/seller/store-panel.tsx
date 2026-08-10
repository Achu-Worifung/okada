"use client";

import { useState } from "react";
import { Button, Field, Notice, StatusChip } from "@/components/developers/ui";
import { ApiError, sellerApi, type Store } from "@/lib/seller-api";

/**
 * Edit the store profile: its name, description and — critically — the pickup
 * location every order's delivery is dispatched from. A store can only open for
 * orders once that location is set (`is_deliverable`).
 */
export function StorePanel({
  token,
  store,
  onChanged,
  onAuthError,
}: {
  token: string;
  store: Store;
  onChanged: (store: Store) => void;
  onAuthError: () => void;
}) {
  const [name, setName] = useState(store.name);
  const [description, setDescription] = useState(store.description ?? "");
  const [address, setAddress] = useState(store.address ?? "");
  const [lat, setLat] = useState(store.lat?.toString() ?? "");
  const [lng, setLng] = useState(store.lng?.toString() ?? "");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setNotice(null);

    const latNum = lat.trim() === "" ? null : Number(lat);
    const lngNum = lng.trim() === "" ? null : Number(lng);
    if (
      (latNum !== null && Number.isNaN(latNum)) ||
      (lngNum !== null && Number.isNaN(lngNum))
    ) {
      setError("Latitude and longitude must be numbers.");
      return;
    }

    setBusy(true);
    try {
      const updated = await sellerApi.updateStore(token, {
        name: name.trim(),
        description: description.trim() === "" ? null : description.trim(),
        address: address.trim() === "" ? null : address.trim(),
        lat: latNum,
        lng: lngNum,
      });
      onChanged(updated);
      setNotice("Store details saved.");
    } catch (caught) {
      if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
      else
        setError(
          caught instanceof ApiError ? caught.message : "Could not save changes.",
        );
    } finally {
      setBusy(false);
    }
  }

  async function toggleOpen() {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      const updated = await sellerApi.updateStore(token, {
        is_open: !store.is_open,
      });
      onChanged(updated);
    } catch (caught) {
      if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
      else
        setError(
          caught instanceof ApiError
            ? caught.message
            : "Could not change the store status.",
        );
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-h3 text-ink">Store</h2>
        <StatusChip tone={store.is_open ? "live" : "neutral"}>
          {store.is_open ? "Open for orders" : "Closed"}
        </StatusChip>
      </div>

      {!store.is_deliverable && (
        <div className="mt-5">
          <Notice tone="error">
            Add your pickup location (address + coordinates) below and save before
            you can open for orders — it&rsquo;s where a rider collects every order.
          </Notice>
        </div>
      )}

      <form onSubmit={save} className="mt-6 flex flex-col gap-5">
        <Field label="Store name" value={name} onChange={setName} required maxLength={120} />
        <div>
          <label className="block text-small font-bold tracking-[-0.01em] text-ink">
            Description
          </label>
          <textarea
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            rows={3}
            maxLength={2000}
            placeholder="What you sell, hours, anything customers should know."
            className="mt-2 w-full rounded-field border border-border bg-surface px-4 py-3 text-body text-ink transition-colors duration-150 placeholder:text-muted hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
          />
        </div>
        <Field
          label="Pickup address"
          value={address}
          onChange={setAddress}
          placeholder="Osu — Oxford Street, Accra"
          maxLength={255}
          hint="Where riders collect orders."
        />
        <div className="grid gap-5 sm:grid-cols-2">
          <Field label="Latitude" value={lat} onChange={setLat} placeholder="5.5560" />
          <Field label="Longitude" value={lng} onChange={setLng} placeholder="-0.1820" />
        </div>

        {error && <Notice tone="error">{error}</Notice>}
        {notice && <Notice tone="success">{notice}</Notice>}

        <div className="flex flex-wrap gap-2">
          <Button type="submit" busy={busy}>
            Save changes
          </Button>
          <Button
            type="button"
            variant={store.is_open ? "danger" : "secondary"}
            busy={busy}
            disabled={!store.is_deliverable && !store.is_open}
            onClick={toggleOpen}
          >
            {store.is_open ? "Close store" : "Open for orders"}
          </Button>
        </div>
      </form>
    </section>
  );
}
