"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { Button, Notice, QuietButton, Spinner } from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  sellerApi,
  type PlaceSuggestion,
  type ResolvedPlace,
} from "@/lib/seller-api";

/**
 * Where a rider collects. The one field that decides whether a store can open.
 *
 * It replaces two inputs labelled "Latitude" and "Longitude". Those asked a
 * market seller in Accra to leave the product, find a coordinate lookup, and
 * carry two decimals back — and then accepted whatever came back, so a typo
 * (55.560 for 5.5560) saved a "deliverable" store whose pickup point was in the
 * Baltic, with every dispatch after it silently wrong.
 *
 * Two paths, both ending at the same confirmed pin:
 *
 *  1. **Search** the address, the same geocoder the app's senders search with,
 *     which returns coordinates and a formatted address together.
 *  2. **Stand at the shop** and use the phone's own GPS, then name the spot so
 *     riders know what to look for. More accurate than any geocoder for "here",
 *     and the only path that works for a stall with no street address.
 *
 * Coordinates are never typed and never shown as an input. They are shown as a
 * read-only pin with a link out to a map, because "is this the right place?" is
 * a question you answer by looking, not by reading six decimal places.
 */

export type StoreLocation = { address: string; lat: number; lng: number };

/** Ghana's bounding box, generously drawn. Used to question, never to block. */
const GH = { minLat: 4.5, maxLat: 11.2, minLng: -3.3, maxLng: 1.2 };

function outsideGhana(lat: number, lng: number): boolean {
  return lat < GH.minLat || lat > GH.maxLat || lng < GH.minLng || lng > GH.maxLng;
}

const mapLink = (lat: number, lng: number) =>
  `https://www.google.com/maps/search/?api=1&query=${lat},${lng}`;

/** "Check it on a map", at the height of every other control in the row.
 *  Styled as {@link QuietButton} — it is an anchor because it opens a page, and
 *  a button-shaped anchor is still an anchor to a screen reader. */
function MapLink({ lat, lng }: { lat: number; lng: number }) {
  return (
    <a
      href={mapLink(lat, lng)}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex h-12 items-center justify-center gap-1.5 rounded-button px-3.5 text-small font-bold text-secondary transition-colors duration-150 hover:bg-soft hover:text-ink"
    >
      <Icon name="pin" size={15} strokeWidth={2.2} aria-hidden="true" />
      Check it on a map
    </a>
  );
}

export function LocationField({
  value,
  onChange,
  disabled = false,
}: {
  value: StoreLocation | null;
  onChange: (value: StoreLocation) => void;
  disabled?: boolean;
}) {
  const [editing, setEditing] = useState(value === null);

  if (value && !editing) {
    return (
      <ConfirmedLocation
        value={value}
        disabled={disabled}
        onChange={() => setEditing(true)}
      />
    );
  }

  return (
    <LocationPicker
      near={value}
      onPicked={(picked) => {
        onChange(picked);
        setEditing(false);
      }}
      onCancel={value ? () => setEditing(false) : undefined}
    />
  );
}

/* ------------------------------------------------------------- confirmed --- */

function ConfirmedLocation({
  value,
  disabled,
  onChange,
}: {
  value: StoreLocation;
  disabled: boolean;
  onChange: () => void;
}) {
  const far = outsideGhana(value.lat, value.lng);
  return (
    <div>
      <p className="text-small font-bold tracking-[-0.01em] text-ink">
        Pickup location
      </p>
      <div className="mt-2 flex flex-wrap items-start justify-between gap-x-4 gap-y-3 rounded-field border border-border bg-surface p-4">
        <div className="flex min-w-0 items-start gap-3">
          <span className="mt-0.5 grid h-9 w-9 flex-none place-items-center rounded-full bg-tint text-tint-ink">
            <Icon name="pin" size={18} strokeWidth={2} />
          </span>
          <div className="min-w-0">
            <p className="text-small font-semibold text-ink">{value.address}</p>
            <p className="mt-0.5 text-micro text-muted">
              {value.lat.toFixed(5)}, {value.lng.toFixed(5)}
            </p>
          </div>
        </div>
        {/* Both controls sit at button height. Checking the pin was a 13px
            inline link — about a third of a thumb — on the one affordance that
            answers "will riders actually be sent to my shop?". */}
        <div className="flex flex-wrap items-center gap-1">
          <MapLink lat={value.lat} lng={value.lng} />
          <QuietButton onClick={onChange} disabled={disabled}>
            Change
          </QuietButton>
        </div>
      </div>
      {far && (
        <div className="mt-3">
          <Notice tone="info" icon="alert">
            This pin is outside Ghana. Riders are dispatched to it exactly as
            saved — check it on a map before you open for orders.
          </Notice>
        </div>
      )}
    </div>
  );
}

/* ---------------------------------------------------------------- picker --- */

type GpsPin = { lat: number; lng: number };

function LocationPicker({
  near,
  onPicked,
  onCancel,
}: {
  near: StoreLocation | null;
  onPicked: (value: StoreLocation) => void;
  onCancel?: () => void;
}) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<PlaceSuggestion[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [searching, setSearching] = useState(false);
  const [resolving, setResolving] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [gps, setGps] = useState<GpsPin | null>(null);
  const [gpsBusy, setGpsBusy] = useState(false);
  const [gpsLabel, setGpsLabel] = useState("");

  const listId = useId();
  const optionId = (index: number) => `${listId}-option-${index}`;
  const inputRef = useRef<HTMLInputElement>(null);
  const gpsLabelRef = useRef<HTMLInputElement>(null);
  // Only the newest search may write results; a slow response for "os" must not
  // land on top of a fast one for "osu".
  const requestRef = useRef(0);

  useEffect(() => {
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setResults([]);
      setOpen(false);
      setSearching(false);
      return;
    }
    const seq = ++requestRef.current;
    setSearching(true);
    const timer = window.setTimeout(() => {
      sellerApi
        .searchPlaces(trimmed, gps ?? near ?? undefined)
        .then((found) => {
          if (seq !== requestRef.current) return;
          // Capped where the list is *built*, not where it is drawn: arrow-key
          // navigation walks `results`, so a rendered subset would let the
          // cursor land on an option that isn't on screen.
          setResults(found.slice(0, 6));
          setOpen(true);
          setActive(-1);
          setError(null);
        })
        .catch((caught) => {
          if (seq !== requestRef.current) return;
          setResults([]);
          setError(
            caught instanceof ApiError && caught.code === "network_error"
              ? "Can't search right now — check your connection and try again."
              : "Search isn't working at the moment. Try again in a minute.",
          );
        })
        .finally(() => {
          if (seq === requestRef.current) setSearching(false);
        });
    }, 300);
    return () => window.clearTimeout(timer);
  }, [query, gps, near]);

  const choose = useCallback(
    async (suggestion: PlaceSuggestion) => {
      setResolving(suggestion.place_id);
      setError(null);
      try {
        const place: ResolvedPlace = await sellerApi.resolvePlace(
          suggestion.place_id,
        );
        onPicked({ address: place.address, lat: place.lat, lng: place.lng });
      } catch (caught) {
        setError(
          caught instanceof ApiError
            ? caught.message
            : "Couldn't pin that place. Pick another, or use your current location.",
        );
      } finally {
        setResolving(null);
      }
    },
    [onPicked],
  );

  function useCurrentLocation() {
    setError(null);
    if (!("geolocation" in navigator)) {
      setError("This browser can't share your location. Search for the address instead.");
      return;
    }
    setGpsBusy(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setGpsBusy(false);
        setGps({
          lat: position.coords.latitude,
          lng: position.coords.longitude,
        });
        setOpen(false);
        // The pin is the hard part and it's done; the name is the easy part, so
        // put the cursor in it rather than making them find it.
        window.setTimeout(() => gpsLabelRef.current?.focus(), 0);
      },
      (positionError) => {
        setGpsBusy(false);
        setError(
          positionError.code === positionError.PERMISSION_DENIED
            ? "Location is blocked for this site. Allow it in your browser, or search for the address instead."
            : "Couldn't get your location. Search for the address instead.",
        );
      },
      { enableHighAccuracy: true, timeout: 12000, maximumAge: 60000 },
    );
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      if (results.length === 0) return;
      event.preventDefault();
      setOpen(true);
      setActive((current) => {
        const next =
          event.key === "ArrowDown"
            ? (current + 1) % results.length
            : (current <= 0 ? results.length : current) - 1;
        return next;
      });
      return;
    }
    if (event.key === "Enter" && open && active >= 0) {
      event.preventDefault();
      void choose(results[active]);
      return;
    }
    if (event.key === "Escape" && open) {
      event.preventDefault();
      setOpen(false);
      setActive(-1);
    }
  }

  /* --- the GPS pin, waiting for a name ------------------------------------ */
  if (gps) {
    const far = outsideGhana(gps.lat, gps.lng);
    return (
      <div>
        <p className="text-small font-bold tracking-[-0.01em] text-ink">
          Pickup location
        </p>
        <div className="mt-2 rounded-field border border-border bg-surface p-4">
          <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
            <p className="flex items-start gap-2 text-small text-secondary">
              <Icon
                name="pin"
                size={17}
                strokeWidth={2.2}
                className="mt-0.5 flex-none text-signal"
              />
              <span>Pinned where you are now.</span>
            </p>
            <MapLink lat={gps.lat} lng={gps.lng} />
          </div>

          <label
            htmlFor={`${listId}-gps-label`}
            className="mt-4 block text-small font-bold tracking-[-0.01em] text-ink"
          >
            What should riders look for?
          </label>
          <input
            id={`${listId}-gps-label`}
            ref={gpsLabelRef}
            value={gpsLabel}
            onChange={(event) => setGpsLabel(event.target.value)}
            maxLength={255}
            placeholder="Blue kiosk beside Osu Presby church"
            aria-describedby={`${listId}-gps-hint`}
            className="mt-2 h-12 w-full rounded-field border border-border bg-surface px-4 text-body text-ink transition-colors duration-150 placeholder:text-muted hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
          />
          <p id={`${listId}-gps-hint`} className="mt-1.5 text-micro text-muted">
            A landmark beats a street name here — this is what the rider reads on
            their phone.
          </p>

          {far && (
            <div className="mt-4">
              <Notice tone="info" icon="alert">
                That pin is outside Ghana. If your phone got it wrong, search for
                the address instead.
              </Notice>
            </div>
          )}

          <div className="mt-4 flex flex-wrap gap-2">
            <Button
              type="button"
              disabled={gpsLabel.trim().length < 3}
              onClick={() =>
                onPicked({
                  address: gpsLabel.trim(),
                  lat: gps.lat,
                  lng: gps.lng,
                })
              }
            >
              Use this location
            </Button>
            <QuietButton
              onClick={() => {
                setGps(null);
                setGpsLabel("");
              }}
            >
              Search instead
            </QuietButton>
          </div>
        </div>
      </div>
    );
  }

  /* --- search ------------------------------------------------------------- */
  return (
    <div>
      <label
        htmlFor={`${listId}-input`}
        className="block text-small font-bold tracking-[-0.01em] text-ink"
      >
        Pickup location
      </label>
      <p id={`${listId}-hint`} className="mt-1 text-micro text-muted">
        Search for your shop, or pin it with your phone if you&rsquo;re standing
        there. Riders collect every order here.
      </p>

      <div className="relative mt-2">
        <Icon
          name="search"
          size={18}
          strokeWidth={2.2}
          aria-hidden="true"
          className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-muted"
        />
        <input
          id={`${listId}-input`}
          ref={inputRef}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={onKeyDown}
          onFocus={() => results.length > 0 && setOpen(true)}
          onBlur={() => window.setTimeout(() => setOpen(false), 120)}
          role="combobox"
          aria-expanded={open}
          aria-controls={`${listId}-list`}
          aria-autocomplete="list"
          aria-describedby={`${listId}-hint`}
          aria-activedescendant={
            open && active >= 0 ? optionId(active) : undefined
          }
          autoComplete="off"
          placeholder="Osu — Oxford Street, Accra"
          className="h-12 w-full rounded-field border border-border bg-surface pl-11 pr-11 text-body text-ink transition-colors duration-150 placeholder:text-muted hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
        />
        {searching && (
          <Spinner className="absolute right-4 top-1/2 -translate-y-1/2 text-slate" />
        )}

        {/* The list is `absolute` inside a `relative` wrapper with no clipping
            ancestor, so it escapes nothing and clips nowhere. */}
        {open && results.length > 0 && (
          <ul
            id={`${listId}-list`}
            role="listbox"
            aria-label="Matching places"
            // Capped at six and sized to fit them: `max-h-72` cut the fifth row
            // through the middle, and half a row of an address reads as a
            // rendering slip rather than as "there is more below".
            className="absolute inset-x-0 top-[calc(100%+6px)] z-20 max-h-[60vh] overflow-y-auto rounded-field border border-border bg-surface py-1"
          >
            {results.map((suggestion, index) => {
              const selected = index === active;
              return (
                <li key={suggestion.place_id} id={optionId(index)} role="option" aria-selected={selected}>
                  <button
                    type="button"
                    // The input's blur fires first on click; mousedown wins the race.
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => void choose(suggestion)}
                    onMouseEnter={() => setActive(index)}
                    className={`flex w-full items-center gap-3 px-4 py-3 text-left transition-colors duration-150 ${
                      selected ? "bg-soft" : "hover:bg-soft"
                    }`}
                  >
                    <Icon
                      name="pin"
                      size={17}
                      strokeWidth={2}
                      className="flex-none text-slate"
                    />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-small font-semibold text-ink">
                        {suggestion.title}
                      </span>
                      <span className="block truncate text-micro text-muted">
                        {suggestion.subtitle}
                      </span>
                    </span>
                    {resolving === suggestion.place_id && (
                      <Spinner className="text-slate" />
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {query.trim().length >= 2 && !searching && results.length === 0 && !error && (
        <p className="mt-2 text-micro text-muted">
          Nothing matched &ldquo;{query.trim()}&rdquo;. Try the area name, or pin
          it with your phone below.
        </p>
      )}

      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button
          type="button"
          variant="secondary"
          busy={gpsBusy}
          onClick={useCurrentLocation}
        >
          {!gpsBusy && <Icon name="pin" size={17} strokeWidth={2.2} />}
          Use my current location
        </Button>
        {onCancel && <QuietButton onClick={onCancel}>Cancel</QuietButton>}
      </div>
    </div>
  );
}
