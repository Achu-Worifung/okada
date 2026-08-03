"use client";

import { useCallback, useEffect, useState } from "react";
import { Button, Notice } from "@/components/developers/ui";
import { Panel, RefreshButton, Toggle, UpdatedStamp } from "@/components/admin/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  adminApi,
  type AdminRegion,
  type PlatformSettings,
} from "@/lib/admin-api";

/**
 * Service areas: where riders can sign up, and how many of them each area takes.
 *
 * The cap is the operational lever — a region stops accepting riders once it's
 * full — so the fill level and the accepting/full/closed state are the two
 * things an operator reads here, and both stay visible on a phone.
 */
export function RegionsPanel({
  adminKey,
  onAuthError,
  settings,
}: {
  adminKey: string;
  onAuthError: () => void;
  settings: PlatformSettings | null;
}) {
  const [regions, setRegions] = useState<AdminRegion[] | null>(null);
  const [readAt, setReadAt] = useState<Date | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [creating, setCreating] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    try {
      setRegions(await adminApi.regions(adminKey));
      setReadAt(new Date());
      setError(null);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(caught instanceof ApiError ? caught.message : "Could not load regions.");
    } finally {
      setBusy(false);
    }
  }, [adminKey, onAuthError]);

  useEffect(() => {
    load();
  }, [load]);

  // Caps are edited from a console held open under a shared key; re-read on
  // focus so one operator can't silently overwrite another's change.
  useEffect(() => {
    window.addEventListener("focus", load);
    return () => window.removeEventListener("focus", load);
  }, [load]);

  const patch = useCallback((updated: AdminRegion) => {
    setRegions((cur) =>
      cur ? cur.map((r) => (r.id === updated.id ? updated : r)) : cur,
    );
  }, []);

  const defaultCap = settings?.default_region_rider_cap ?? null;

  return (
    <div className="flex flex-col gap-5">
      {error && <Notice tone="error">{error}</Notice>}

      <Panel
        title="Service areas"
        description="Riders pick one of these at signup. A region stops taking new riders once it hits its cap, or when you close it."
        action={
          <div className="flex items-center gap-2">
            <UpdatedStamp at={readAt} />
            <RefreshButton
              onRefresh={load}
              busy={busy}
              label="Refresh the region list"
            />
            <Button
              variant={creating ? "secondary" : "primary"}
              onClick={() => setCreating((c) => !c)}
              aria-expanded={creating}
              className="!h-11 !px-4"
            >
              {creating ? "Cancel" : "New region"}
            </Button>
          </div>
        }
      >
        {creating && (
          <NewRegionForm
            adminKey={adminKey}
            defaultCap={defaultCap}
            onAuthError={onAuthError}
            onCancel={() => setCreating(false)}
            onCreated={(region) => {
              setRegions((cur) => (cur ? [...cur, region] : [region]));
              setCreating(false);
            }}
          />
        )}

        {regions === null ? (
          <p className="py-8 text-center text-small text-muted" role="status">
            Loading regions…
          </p>
        ) : regions.length === 0 ? (
          <div className="rounded-card border border-dashed border-border px-6 py-12 text-center">
            <Icon name="pin" size={26} strokeWidth={1.6} className="mx-auto text-muted" />
            <p className="mt-3 text-body font-extrabold text-ink">
              No service areas yet
            </p>
            <p className="measure mx-auto mt-1.5 text-small text-secondary">
              Riders choose a region when they sign up, so nobody can join until
              at least one exists.
            </p>
            <button
              type="button"
              onClick={() => setCreating(true)}
              className="mt-4 inline-flex h-11 items-center gap-1.5 rounded-button bg-signal px-4 text-small font-bold text-white transition-colors hover:bg-[#00693c]"
            >
              <Icon name="plus" size={15} strokeWidth={2.4} />
              Add the first region
            </button>
          </div>
        ) : (
          <ul className="flex flex-col gap-3">
            {regions.map((region) => (
              <RegionRow
                key={region.id}
                region={region}
                adminKey={adminKey}
                defaultCap={defaultCap}
                onAuthError={onAuthError}
                onSaved={patch}
              />
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}

/** "Accepting" / "Full" / "Closed" — three words, not three colours, so the
 *  state survives grayscale, colour-blindness, and a screen reader. */
function regionState(region: AdminRegion): {
  label: string;
  className: string;
} {
  if (!region.is_active) {
    return { label: "Closed", className: "bg-soft text-muted" };
  }
  if (region.accepting_riders) {
    return { label: "Accepting", className: "bg-tint text-tint-ink" };
  }
  return { label: "Full", className: "bg-[#fbf1de] text-[#8a5e13]" };
}

function Capacity({ region }: { region: AdminRegion }) {
  const full = region.rider_count >= region.rider_cap;
  const fill = region.rider_cap > 0 ? region.rider_count / region.rider_cap : 1;
  return (
    <div className="w-full sm:w-40">
      <div className="flex items-baseline justify-between gap-2">
        <span className="text-small font-bold text-ink">
          {region.rider_count}
          <span className="text-muted"> of {region.rider_cap}</span>
        </span>
        <span className="text-micro text-muted">riders</span>
      </div>
      <div className="mt-1.5 h-1.5 w-full overflow-hidden rounded-full bg-soft">
        <span
          aria-hidden="true"
          className={`block h-full rounded-full ${full ? "bg-[#8a5e13]" : "bg-signal"}`}
          style={{ width: `${Math.min(100, fill * 100)}%` }}
        />
      </div>
    </div>
  );
}

function RegionRow({
  region,
  adminKey,
  defaultCap,
  onAuthError,
  onSaved,
}: {
  region: AdminRegion;
  adminKey: string;
  defaultCap: number | null;
  onAuthError: () => void;
  onSaved: (region: AdminRegion) => void;
}) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState(region.name);
  const [cap, setCap] = useState(
    region.rider_cap_override === null ? "" : String(region.rider_cap_override),
  );
  const [active, setActive] = useState(region.is_active);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  // Re-seed the form whenever the row is reopened, so a discarded edit doesn't
  // linger and get saved later by accident.
  function toggle() {
    if (!open) {
      setName(region.name);
      setCap(region.rider_cap_override === null ? "" : String(region.rider_cap_override));
      setActive(region.is_active);
      setError(null);
    }
    setSaved(false);
    setOpen((o) => !o);
  }

  const capValue = cap.trim() === "" ? null : Number(cap);
  const capValid = capValue === null || (Number.isInteger(capValue) && capValue >= 0);
  const dirty =
    name.trim() !== region.name ||
    active !== region.is_active ||
    capValue !== region.rider_cap_override;

  async function save() {
    if (!name.trim()) return setError("A region needs a name.");
    if (!capValid) return setError("The rider cap must be a whole number of 0 or more.");
    setBusy(true);
    setError(null);
    try {
      onSaved(
        await adminApi.updateRegion(adminKey, region.id, {
          name: name.trim(),
          rider_cap: capValue,
          is_active: active,
        }),
      );
      // Announce the save rather than just collapsing the row — a silent close
      // is indistinguishable from a no-op to anyone not watching the list.
      setSaved(true);
      setOpen(false);
      window.setTimeout(() => setSaved(false), 4000);
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(caught instanceof ApiError ? caught.message : "Could not save the region.");
    } finally {
      setBusy(false);
    }
  }

  const state = regionState(region);
  const capId = `region-cap-${region.id}`;

  return (
    <li className="overflow-hidden rounded-card border border-border bg-surface">
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        // Spelled out, so a screen reader doesn't read the raw slug and
        // announce the fraction slash.
        aria-label={`${region.name}, ${state.label}, ${region.rider_count} of ${region.rider_cap} riders`}
        className="flex w-full items-center gap-4 p-4 text-left transition-colors duration-150 hover:bg-soft"
      >
        <span
          aria-hidden="true"
          className={`grid h-10 w-10 flex-none place-items-center rounded-full ${
            region.is_active ? "bg-tint text-tint-ink" : "bg-soft text-muted"
          }`}
        >
          <Icon name="pin" size={18} strokeWidth={2.2} />
        </span>

        <span aria-hidden="true" className="min-w-0 flex-1">
          <span className="block truncate text-body font-semibold text-ink">
            {region.name}
          </span>
          <span className="mt-0.5 block truncate font-mono text-micro text-muted">
            {region.slug}
          </span>
        </span>

        <span aria-hidden="true" className="hidden flex-none sm:block">
          <Capacity region={region} />
        </span>

        <span
          aria-hidden="true"
          className={`inline-flex flex-none items-center rounded-full px-2.5 py-1 text-micro font-bold ${state.className}`}
        >
          {state.label}
        </span>

        <Icon
          name="chevronDown"
          size={18}
          strokeWidth={2}
          aria-hidden="true"
          className={`flex-none text-muted transition-transform duration-200 ${open ? "rotate-180" : ""}`}
        />
      </button>

      {saved && !open && (
        <p
          role="status"
          className="border-t border-divider bg-tint px-4 py-2 text-micro font-bold text-tint-ink"
        >
          Saved.
        </p>
      )}

      {open && (
        <div className="border-t border-divider bg-soft/40 p-4 sm:p-5">
          {/* Capacity is hidden in the collapsed row on a phone — restore it
              here so "is Tema full?" is answerable on the device an ops lead
              actually carries. */}
          <div className="mb-4 sm:hidden">
            <Capacity region={region} />
          </div>

          {error && (
            <p className="mb-3 text-micro font-semibold text-[#a3211e]" role="alert">
              {error}
            </p>
          )}

          <form
            onSubmit={(event) => {
              event.preventDefault();
              if (dirty && capValid) save();
            }}
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label
                  htmlFor={`region-name-${region.id}`}
                  className="block text-small font-bold text-ink"
                >
                  Name
                </label>
                <input
                  id={`region-name-${region.id}`}
                  type="text"
                  value={name}
                  maxLength={120}
                  onChange={(e) => setName(e.target.value)}
                  className="mt-2 h-11 w-full rounded-field border border-border bg-surface px-3.5 text-small text-ink focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
                />
              </div>
              <div>
                <label htmlFor={capId} className="block text-small font-bold text-ink">
                  Rider cap
                </label>
                <input
                  id={capId}
                  type="number"
                  inputMode="numeric"
                  min={0}
                  step={1}
                  value={cap}
                  placeholder="Platform default"
                  onChange={(e) => setCap(e.target.value)}
                  onWheel={(e) => e.currentTarget.blur()}
                  aria-describedby={`${capId}-hint`}
                  className="mt-2 h-11 w-full rounded-field border border-border bg-surface px-3.5 text-small text-ink placeholder:text-muted focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
                />
                <p id={`${capId}-hint`} className="mt-1.5 text-micro text-muted">
                  {defaultCap === null
                    ? "Leave blank to follow the platform default."
                    : `Leave blank to follow the platform default of ${defaultCap} riders.`}
                </p>
              </div>
            </div>

            <div className="mt-5">
              <Toggle
                checked={active}
                onChange={setActive}
                label="Open for signups"
                hint="Closing a region stops new riders joining it. Riders already in it keep working."
              />
            </div>

            <div className="mt-5 flex items-center gap-3">
              <Button type="submit" busy={busy} disabled={!dirty || !capValid}>
                Save region
              </Button>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="px-3 py-3 text-small font-bold text-secondary transition-colors hover:text-ink"
              >
                Cancel
              </button>
            </div>
          </form>
        </div>
      )}
    </li>
  );
}

/** Slug the backend will accept: lowercase, digits and single hyphens. */
function slugify(value: string): string {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

function NewRegionForm({
  adminKey,
  defaultCap,
  onAuthError,
  onCancel,
  onCreated,
}: {
  adminKey: string;
  defaultCap: number | null;
  onAuthError: () => void;
  onCancel: () => void;
  onCreated: (region: AdminRegion) => void;
}) {
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [slugTouched, setSlugTouched] = useState(false);
  const [cap, setCap] = useState("");
  // A new region that goes live on save gives no chance to check the cap
  // first, so opening it is a deliberate second step.
  const [openNow, setOpenNow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const effectiveSlug = slugTouched ? slug : slugify(name);
  const capValue = cap.trim() === "" ? null : Number(cap);
  const capValid = capValue === null || (Number.isInteger(capValue) && capValue >= 0);

  async function create() {
    if (!name.trim() || !effectiveSlug) return setError("A name and slug are required.");
    if (!capValid) return setError("The rider cap must be a whole number of 0 or more.");
    setBusy(true);
    setError(null);
    try {
      onCreated(
        await adminApi.createRegion(adminKey, {
          name: name.trim(),
          slug: effectiveSlug,
          rider_cap: capValue,
          is_active: openNow,
        }),
      );
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(
        caught instanceof ApiError ? caught.message : "Could not create the region.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (name.trim() && capValid) create();
      }}
      className="mb-5 rounded-card border border-dashed border-border bg-soft/40 p-4 sm:p-5"
    >
      {error && (
        <p className="mb-3 text-micro font-semibold text-[#a3211e]" role="alert">
          {error}
        </p>
      )}
      <div className="grid gap-4 sm:grid-cols-3">
        <div>
          <label htmlFor="new-region-name" className="block text-small font-bold text-ink">
            Name
          </label>
          <input
            id="new-region-name"
            type="text"
            value={name}
            maxLength={120}
            placeholder="Kumasi"
            autoFocus
            onChange={(e) => setName(e.target.value)}
            className="mt-2 h-11 w-full rounded-field border border-border bg-surface px-3.5 text-small text-ink placeholder:text-muted focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
          />
        </div>
        <div>
          <label htmlFor="new-region-slug" className="block text-small font-bold text-ink">
            Slug
          </label>
          <input
            id="new-region-slug"
            type="text"
            value={effectiveSlug}
            maxLength={60}
            placeholder="kumasi"
            onChange={(e) => {
              setSlugTouched(true);
              setSlug(slugify(e.target.value));
            }}
            className="mt-2 h-11 w-full rounded-field border border-border bg-surface px-3.5 font-mono text-small text-ink placeholder:text-muted focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
          />
        </div>
        <div>
          <label htmlFor="new-region-cap" className="block text-small font-bold text-ink">
            Rider cap
          </label>
          <input
            id="new-region-cap"
            type="number"
            inputMode="numeric"
            min={0}
            step={1}
            value={cap}
            placeholder="Platform default"
            onChange={(e) => setCap(e.target.value)}
            onWheel={(e) => e.currentTarget.blur()}
            aria-describedby="new-region-cap-hint"
            className="mt-2 h-11 w-full rounded-field border border-border bg-surface px-3.5 text-small text-ink placeholder:text-muted focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
          />
          <p id="new-region-cap-hint" className="mt-1.5 text-micro text-muted">
            {defaultCap === null ? "Blank uses the default." : `Blank uses ${defaultCap}.`}
          </p>
        </div>
      </div>

      <div className="mt-5">
        <Toggle
          checked={openNow}
          onChange={setOpenNow}
          label="Open for signups straight away"
          hint="Leave off to create it closed and check the cap before riders can join."
        />
      </div>

      <div className="mt-5 flex items-center gap-3">
        <Button type="submit" busy={busy} disabled={!name.trim() || !capValid}>
          Create region
        </Button>
        <button
          type="button"
          onClick={onCancel}
          className="px-3 py-3 text-small font-bold text-secondary transition-colors hover:text-ink"
        >
          Cancel
        </button>
      </div>
    </form>
  );
}
