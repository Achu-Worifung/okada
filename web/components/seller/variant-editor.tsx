"use client";

import { useMemo, useRef, useState } from "react";
import { Button, QuietButton } from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import {
  comboKey,
  comboLabel,
  reconcileMatrix,
  type DraftVariant,
} from "@/lib/variant-model";
import type {
  Attribute,
  AttributeGroup,
  ItemAttributeSelection,
  ItemImageSet,
} from "@/lib/seller-api";

/**
 * The attribute-driven half of the item editor.
 *
 * Two steps, in the order a seller thinks in them: *what does this come in*
 * (tick the values), then *what does each one cost* (fill the table the ticks
 * generated). The table is never typed from scratch — a shirt in 3 colours and
 * 4 sizes is twelve rows, and asking anyone to enter twelve rows by hand is how
 * a catalog stops being maintained.
 *
 * Retyping is the thing this screen is designed against, which is why the
 * matrix is *reconciled* rather than rebuilt whenever the ticks change: see
 * {@link reconcileMatrix}.
 */
export function VariantEditor({
  attributes,
  groups,
  imageSets,
  selection,
  variants,
  itemPrice,
  onChange,
}: {
  attributes: Attribute[];
  groups: AttributeGroup[];
  /** Photo sets already uploaded for this item, to point rows at. */
  imageSets: ItemImageSet[];
  selection: ItemAttributeSelection[];
  variants: DraftVariant[];
  /** Seeds the price of a newly generated row. */
  itemPrice: string;
  onChange: (next: {
    selection: ItemAttributeSelection[];
    variants: DraftVariant[];
  }) => void;
}) {
  const [picking, setPicking] = useState(selection.length === 0);
  // Rows the seller has unticked since opening this form. Kept so a mis-click
  // — or a change of mind — doesn't cost them the price and stock they typed;
  // a ref rather than state because nothing renders from it.
  const retired = useRef(new Map<string, DraftVariant>());

  const chosen = useMemo(
    () => new Set(selection.map((entry) => entry.name)),
    [selection],
  );

  /** Apply a new selection and pull the table along with it. */
  function apply(next: ItemAttributeSelection[]) {
    for (const variant of variants) {
      retired.current.set(comboKey(variant.option_values), variant);
    }
    onChange({
      selection: next,
      variants: reconcileMatrix(next, variants, itemPrice, retired.current),
    });
  }

  function toggleAttribute(attribute: Attribute) {
    const already = selection.find((entry) => entry.name === attribute.name);
    apply(
      already
        ? selection.filter((entry) => entry.name !== attribute.name)
        : [
            ...selection,
            {
              attribute_id: attribute.id,
              name: attribute.name,
              type: attribute.type,
              selected: [],
            },
          ],
    );
  }

  function toggleValue(name: string, value: string) {
    apply(
      selection.map((entry) =>
        entry.name === name
          ? {
              ...entry,
              selected: entry.selected.includes(value)
                ? entry.selected.filter((v) => v !== value)
                : [...entry.selected, value],
            }
          : entry,
      ),
    );
  }

  function applyGroup(group: AttributeGroup) {
    const additions = group.attributes
      .filter((attribute) => !chosen.has(attribute.name))
      .map((attribute) => ({
        attribute_id: attribute.id,
        name: attribute.name,
        type: attribute.type,
        selected: [] as string[],
      }));
    apply([...selection, ...additions]);
  }

  function set(index: number, patch: Partial<DraftVariant>) {
    onChange({
      selection,
      variants: variants.map((variant, i) =>
        i === index ? { ...variant, ...patch } : variant,
      ),
    });
  }

  if (attributes.length === 0) {
    return (
      <p className="rounded-field border border-dashed border-border px-4 py-4 text-small text-secondary">
        Set up your options first — sizes, colours, portions — under{" "}
        <span className="font-bold text-ink">Catalog → Options</span>. Then this
        item can be sold in more than one of them.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      {/* ---- step one: what does it come in? ---- */}
      <div>
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <p className="text-small font-bold text-ink">Comes in</p>
          {selection.length > 0 && (
            <QuietButton onClick={() => setPicking((open) => !open)}>
              {picking ? "Done" : "Change"}
            </QuietButton>
          )}
        </div>

        {picking && (
          <div className="mt-2.5 rounded-field border border-border p-4">
            <ul className="flex flex-wrap gap-2">
              {attributes.map((attribute) => {
                const on = chosen.has(attribute.name);
                return (
                  <li key={attribute.id}>
                    <button
                      type="button"
                      aria-pressed={on}
                      onClick={() => toggleAttribute(attribute)}
                      className={`inline-flex h-11 items-center gap-2 rounded-field border px-3.5 text-small font-bold transition-colors duration-150 ${
                        on
                          ? "border-tint-border bg-tint text-tint-ink"
                          : "border-border text-secondary hover:border-slate hover:text-ink"
                      }`}
                    >
                      {on && <Icon name="check" size={15} strokeWidth={2.6} />}
                      {attribute.name}
                    </button>
                  </li>
                );
              })}
            </ul>

            {groups.length > 0 && (
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <span className="text-micro font-semibold text-muted">
                  Or a group:
                </span>
                {groups.map((group) => (
                  <QuietButton key={group.id} onClick={() => applyGroup(group)}>
                    {group.name}
                  </QuietButton>
                ))}
              </div>
            )}
          </div>
        )}
      </div>

      {/* ---- step two: which values? ---- */}
      {selection.map((entry) => {
        const attribute = attributes.find((a) => a.name === entry.name);
        return (
          <fieldset key={entry.name} className="min-w-0">
            <legend className="text-small font-bold text-ink">
              {entry.name}
              <span className="ml-2 font-semibold text-muted">
                {entry.selected.length} picked
              </span>
            </legend>
            <ul className="mt-2 flex flex-wrap gap-2">
              {(attribute?.options ?? entry.selected).map((value) => {
                const on = entry.selected.includes(value);
                return (
                  <li key={value}>
                    <button
                      type="button"
                      aria-pressed={on}
                      onClick={() => toggleValue(entry.name, value)}
                      className={`inline-flex h-10 items-center rounded-field border px-3 text-small font-semibold transition-colors duration-150 ${
                        on
                          ? "border-signal bg-tint text-tint-ink"
                          : "border-border text-secondary hover:border-slate hover:text-ink"
                      }`}
                    >
                      {value}
                    </button>
                  </li>
                );
              })}
            </ul>
          </fieldset>
        );
      })}

      {/* ---- step three: price and stock each one ---- */}
      {variants.length > 0 && (
        <div>
          <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
            <p className="text-small font-bold text-ink">
              {variants.length} to price
            </p>
            <p className="text-micro text-muted">
              Leave stock blank if you don&rsquo;t count it.
            </p>
          </div>

          {/* A table on a desktop, stacked cards on a phone. The same six
              fields either way — a horizontally scrolling table of number
              inputs is not something anyone fills in on a 390px screen. */}
          <ul className="mt-3 flex flex-col gap-2.5">
            {variants.map((variant, index) => (
              <li
                key={variant.sku || index}
                className={`rounded-field border p-3.5 ${
                  variant.is_active
                    ? "border-border bg-surface"
                    : "border-divider bg-softer"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
                  <span className="min-w-0 truncate text-small font-bold text-ink">
                    {comboLabel(variant.option_values) || "Standard"}
                  </span>
                  <label className="flex flex-none cursor-pointer items-center gap-2 text-small font-semibold text-secondary">
                    <input
                      type="checkbox"
                      checked={variant.is_active}
                      onChange={() =>
                        set(index, { is_active: !variant.is_active })
                      }
                      className="h-[18px] w-[18px] accent-[var(--color-signal)]"
                    />
                    On sale
                  </label>
                </div>

                <div className="mt-3 grid gap-3 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_minmax(0,1fr)]">
                  <Cell
                    label="Code"
                    value={variant.sku}
                    onChange={(value) => set(index, { sku: value })}
                    placeholder="SIZ-M"
                  />
                  <Cell
                    label="Price"
                    value={variant.price}
                    onChange={(value) => set(index, { price: value })}
                    inputMode="decimal"
                    placeholder="35.00"
                  />
                  <Cell
                    label="Stock"
                    value={variant.stock}
                    onChange={(value) => set(index, { stock: value })}
                    inputMode="numeric"
                    placeholder="—"
                  />
                </div>

                {imageSets.length > 0 && (
                  <label className="mt-3 block">
                    <span className="text-micro font-bold text-secondary">
                      Photos
                    </span>
                    <select
                      value={variant.image_set_id ?? ""}
                      onChange={(event) =>
                        set(index, {
                          image_set_id: event.target.value || null,
                        })
                      }
                      className="mt-1.5 h-11 w-full rounded-field border border-border bg-surface px-3 text-small text-ink transition-colors duration-150 hover:border-slate focus:border-signal focus:outline-none"
                    >
                      <option value="">No photos</option>
                      {imageSets.map((set_, position) => (
                        <option key={set_.id} value={set_.id}>
                          {set_.label || `Set ${position + 1}`} ·{" "}
                          {set_.images.length} photo
                          {set_.images.length === 1 ? "" : "s"}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {selection.length > 0 && variants.length === 0 && (
        <p className="rounded-field border border-dashed border-border px-4 py-4 text-small text-secondary">
          Pick at least one value above and the list to price appears here.
        </p>
      )}
    </div>
  );
}

/** One labelled input inside a variant row. Compact by design — this is a grid
 *  of many, and the full Field's 48px + hint would triple the row height. */
function Cell({
  label,
  value,
  onChange,
  ...rest
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
} & Omit<React.InputHTMLAttributes<HTMLInputElement>, "value" | "onChange">) {
  return (
    <label className="block min-w-0">
      <span className="text-micro font-bold text-secondary">{label}</span>
      <input
        {...rest}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="mt-1.5 h-11 w-full rounded-field border border-border bg-surface px-3 text-small text-ink transition-colors duration-150 placeholder:text-muted hover:border-slate focus:border-signal focus:outline-none"
      />
    </label>
  );
}

/** The plain-language summary a collapsed item shows: "3 options · 12 in stock".
 *
 *  A flat item that counts its shelf has a stock line and no options, so the
 *  count is omitted rather than reported as "1 option" — the seller never made
 *  an option, and being told they have one reads as a bug. */
export function VariantSummary({
  count,
  stock,
}: {
  count: number;
  stock: number | null;
}) {
  if (count === 0 && stock === null) return null;
  return (
    <span className="text-small font-semibold text-muted">
      {count > 0 && `${count} option${count === 1 ? "" : "s"}`}
      {count > 0 && stock !== null && " · "}
      {stock !== null && `${stock} in stock`}
    </span>
  );
}

/** Add-a-photo button + the gallery it fills, grouped into sets. */
export function GalleryField({
  sets,
  onAdd,
  onRemove,
  imageUrl,
  busy,
}: {
  sets: ItemImageSet[];
  onAdd: (file: File, setId: string | null, label: string) => Promise<void>;
  onRemove: (imageId: string) => Promise<void>;
  imageUrl: (id: string) => string;
  busy: boolean;
}) {
  return (
    <div>
      <p className="text-small font-bold text-ink">Photos</p>
      <p className="mt-1 text-micro text-muted">
        Group them into sets — one per colour, say — and each option can point
        at the set that shows it.
      </p>

      <ul className="mt-3 flex flex-col gap-3">
        {sets.map((set_, position) => (
          <li key={set_.id} className="rounded-field border border-border p-3.5">
            <p className="text-small font-bold text-ink">
              {set_.label || `Set ${position + 1}`}
            </p>
            <ul className="mt-2.5 flex flex-wrap gap-2">
              {set_.images.map((image) => (
                <li key={image.id} className="relative">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={imageUrl(image.id)}
                    alt=""
                    className="h-20 w-20 rounded-field border border-divider object-cover"
                  />
                  <button
                    type="button"
                    aria-label="Remove photo"
                    disabled={busy}
                    onClick={() => void onRemove(image.id)}
                    className="absolute -right-1.5 -top-1.5 grid h-7 w-7 place-items-center rounded-full border border-border bg-surface text-muted shadow-[0_2px_6px_rgba(10,10,10,0.12)] transition-colors duration-150 hover:text-[#a3211e] disabled:opacity-50"
                  >
                    <Icon name="x" size={13} strokeWidth={2.6} />
                  </button>
                </li>
              ))}
              <li>
                <AddPhoto
                  busy={busy}
                  onPick={(file) => void onAdd(file, set_.id, "")}
                />
              </li>
            </ul>
          </li>
        ))}
      </ul>

      <div className="mt-3">
        <AddPhoto
          busy={busy}
          label={sets.length === 0 ? "Add a photo" : "Start another set"}
          onPick={(file) => void onAdd(file, null, "")}
        />
      </div>
    </div>
  );
}

function AddPhoto({
  busy,
  label,
  onPick,
}: {
  busy: boolean;
  label?: string;
  onPick: (file: File) => void;
}) {
  return (
    <label
      className={`inline-flex cursor-pointer items-center justify-center gap-2 rounded-field border border-dashed border-border text-small font-bold text-secondary transition-colors duration-150 hover:border-slate hover:text-ink ${
        label ? "h-11 px-4" : "h-20 w-20"
      } ${busy ? "pointer-events-none opacity-50" : ""}`}
    >
      <Icon name="plus" size={label ? 17 : 20} strokeWidth={2.4} />
      {label}
      <input
        type="file"
        accept="image/jpeg,image/png,image/webp"
        className="sr-only"
        disabled={busy}
        onChange={(event) => {
          const file = event.target.files?.[0];
          // Reset so picking the same file twice still fires a change.
          event.target.value = "";
          if (file) onPick(file);
        }}
      />
    </label>
  );
}
