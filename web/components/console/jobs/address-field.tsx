"use client";

/**
 * An address, typed the way a dispatcher gets one: out loud, over the phone.
 *
 * A job needs coordinates, and nobody taking a booking has any. So this is a
 * combobox over `GET /fleet/places/autocomplete` — the console's own route,
 * not the public one, because the public route carries no tenant and would
 * suggest another fleet's saved places while filling that fleet's geocode
 * cache (see the note on the route itself).
 *
 * A listbox rather than `<datalist>`: each suggestion has a title and a
 * subtitle — "A&C Mall" and "East Legon, Accra" — and a datalist can show one
 * string. The two together are what let somebody tell two Oxford Streets apart.
 *
 * Resolution is separate from suggestion, and the field is not "filled in"
 * until it has happened: the caller receives coordinates or nothing, never a
 * string that looks like an address and has no place behind it.
 */

import { useEffect, useId, useRef, useState } from "react";
import { Spinner } from "@/components/ui";
import { ApiError, fleetApi, type ResolvedPlace } from "@/lib/fleet-api";

export function AddressField({
  label,
  value,
  onResolved,
}: {
  label: string;
  /** The chosen place, or null while the dispatcher is still typing. */
  value: ResolvedPlace | null;
  onResolved: (place: ResolvedPlace | null) => void;
}) {
  const id = useId();
  const listId = `${id}-list`;
  const [query, setQuery] = useState("");
  const [options, setOptions] = useState<
    { place_id: string; title: string; subtitle: string }[]
  >([]);
  const [active, setActive] = useState(-1);
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sequence = useRef(0);

  // Debounced, and sequence-numbered for the same reason `useLiveQuery` is: a
  // slow response for "Os" must not land after a fast one for "Osu" and put
  // the earlier suggestions back under the cursor.
  useEffect(() => {
    if (value !== null) return;
    const text = query.trim();
    if (text.length < 3) {
      setOptions([]);
      return;
    }
    const seq = ++sequence.current;
    const timer = window.setTimeout(async () => {
      setBusy(true);
      try {
        const found = await fleetApi.addresses(text);
        if (seq !== sequence.current) return;
        setOptions(found);
        setOpen(true);
        setActive(-1);
        setError(null);
      } catch (caught) {
        if (seq !== sequence.current) return;
        setOptions([]);
        setError(
          caught instanceof ApiError
            ? caught.message
            : "Couldn't search addresses.",
        );
      } finally {
        if (seq === sequence.current) setBusy(false);
      }
    }, 300);
    return () => window.clearTimeout(timer);
  }, [query, value]);

  async function choose(placeId: string, title: string) {
    setOpen(false);
    setQuery(title);
    setBusy(true);
    try {
      const place = await fleetApi.resolveAddress(placeId);
      onResolved(place);
      setQuery(place.address);
      setError(null);
    } catch (caught) {
      // Resolution failing leaves the field *unfilled* rather than half-filled:
      // a booking needs coordinates, and an address with none behind it would
      // send a rider to a pin at the equator.
      onResolved(null);
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Couldn't pin that address down.",
      );
    } finally {
      setBusy(false);
    }
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (!open || options.length === 0) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : options.length - 1;
      setActive((current) => (current + step + 1) % options.length);
    } else if (event.key === "Enter" && active >= 0) {
      event.preventDefault();
      choose(options[active].place_id, options[active].title);
    } else if (event.key === "Escape") {
      setOpen(false);
    }
  }

  return (
    <div className="relative">
      <label
        htmlFor={id}
        className="block text-small font-bold tracking-label text-ink"
      >
        {label}
      </label>
      <div className="relative mt-1.5">
        <input
          id={id}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={
            active >= 0 ? `${listId}-${active}` : undefined
          }
          autoComplete="off"
          value={query}
          placeholder="Start typing an address"
          onChange={(event) => {
            setQuery(event.target.value);
            // Editing after choosing un-chooses: the coordinates belonged to
            // the old text, and keeping them would book the old place under
            // the new name.
            if (value !== null) onResolved(null);
          }}
          onKeyDown={onKeyDown}
          onBlur={() => window.setTimeout(() => setOpen(false), 120)}
          className="h-12 w-full rounded-field border border-border bg-surface px-3.5 text-body text-ink outline-none transition-colors focus:border-signal"
        />
        {busy && (
          <span className="absolute right-3 top-1/2 -translate-y-1/2">
            <Spinner />
          </span>
        )}
      </div>

      {value !== null && (
        <p className="mt-1.5 flex items-center gap-1.5 text-micro text-signal">
          Pinned at {value.lat.toFixed(4)}, {value.lng.toFixed(4)}
        </p>
      )}
      {error && <p className="mt-1.5 text-micro text-[#a3211e]">{error}</p>}

      {open && options.length > 0 && (
        <ul
          id={listId}
          role="listbox"
          className="absolute z-20 mt-1 max-h-64 w-full overflow-auto rounded-card border border-border bg-surface py-1 shadow-[0_12px_28px_rgba(10,10,10,0.12)]"
        >
          {options.map((option, index) => (
            <li
              key={option.place_id}
              id={`${listId}-${index}`}
              role="option"
              aria-selected={index === active}
              // onMouseDown, not onClick: blur fires first on a click and would
              // close the list out from under the pointer.
              onMouseDown={(event) => {
                event.preventDefault();
                choose(option.place_id, option.title);
              }}
              className={`cursor-pointer px-3.5 py-2.5 ${
                index === active ? "bg-tint" : "hover:bg-soft"
              }`}
            >
              <p className="truncate text-small font-bold text-ink">
                {option.title}
              </p>
              <p className="truncate text-micro text-muted">{option.subtitle}</p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
