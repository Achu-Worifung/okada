/**
 * The maths behind the item editor's variant matrix.
 *
 * Kept apart from the components because it is the part with rules rather than
 * markup: which combinations exist, what each one is called, and — the load
 * bearing one — how a matrix that is regenerated keeps the prices and stock the
 * seller already typed.
 */

import type {
  ItemAttributeSelection,
  StoreItem,
  Variant,
  VariantInput,
} from "@/lib/seller-api";

/** A row of the editor's table. Mirrors VariantInput plus what the UI needs. */
export type DraftVariant = {
  sku: string;
  option_values: Record<string, string>;
  /** Strings, not numbers: these are inputs, and "" is a state a number isn't.
   *  Parsed on save, so a half-typed "12." never becomes NaN mid-keystroke. */
  price: string;
  stock: string;
  is_active: boolean;
  image_set_id: string | null;
};

/**
 * Every combination of the ticked values, in the order the attributes are
 * listed — so Size × Colour reads S/black, S/white, M/black, and not a shuffle
 * that moves every row each time a value is added.
 *
 * Attributes with nothing ticked sit the round out rather than collapsing the
 * product to zero rows.
 */
export function buildMatrix(
  selection: ItemAttributeSelection[],
): Record<string, string>[] {
  const dimensions = selection.filter((entry) => entry.selected.length > 0);
  if (dimensions.length === 0) return [];

  let combos: Record<string, string>[] = [{}];
  for (const dimension of dimensions) {
    const next: Record<string, string>[] = [];
    for (const combo of combos) {
      for (const value of dimension.selected) {
        next.push({ ...combo, [dimension.name]: value });
      }
    }
    combos = next;
  }
  return combos;
}

/** A stable identity for a combination, independent of key order. */
export function comboKey(values: Record<string, string>): string {
  return Object.keys(values)
    .sort()
    .map((key) => `${key}=${values[key]}`)
    .join("|");
}

/** "black · M" — how a combination is named to a human. */
export function comboLabel(values: Record<string, string>): string {
  return Object.values(values).filter(Boolean).join(" · ");
}

/**
 * A readable SKU derived from the values: {Size: "M", Colour: "black"} becomes
 * `SIZ-M-COL-BLACK`.
 *
 * Derived rather than random because the seller reads it on a packing list and
 * has to know which shirt it means without a lookup. Editable afterwards — a
 * shop with its own numbering has a better answer than this one.
 */
export function skuFor(values: Record<string, string>): string {
  const parts: string[] = [];
  for (const [name, value] of Object.entries(values)) {
    if (!value) continue;
    const prefix = name.replace(/[^a-zA-Z0-9]/g, "").slice(0, 3).toUpperCase();
    const tail = value.replace(/[^a-zA-Z0-9]/g, "").toUpperCase();
    parts.push(prefix ? `${prefix}-${tail}` : tail);
  }
  return parts.join("-") || "DEFAULT";
}

/**
 * Rebuild the table after the ticked values changed, keeping what was typed.
 *
 * This is why the matrix is regenerated rather than replaced. A seller who adds
 * one colour to a shirt that already has three sizes priced would otherwise
 * watch twelve prices and twelve stock counts reset to blank — so a combination
 * that survives keeps its row exactly as it was, and only genuinely new
 * combinations arrive empty (seeded from the item's own price, which is nearly
 * always right).
 */
export function reconcileMatrix(
  selection: ItemAttributeSelection[],
  current: DraftVariant[],
  fallbackPrice: string,
  /** Rows unticked earlier in this editing session. Consulted before a row is
   *  treated as new, so unticking "Family" and changing your mind restores the
   *  120 you typed instead of resetting it to the item's price. */
  remembered?: Map<string, DraftVariant>,
): DraftVariant[] {
  const combos = buildMatrix(selection);
  if (combos.length === 0) return [];

  const existing = new Map(
    current.map((variant) => [comboKey(variant.option_values), variant]),
  );

  return combos.map((values) => {
    const key = comboKey(values);
    const kept = existing.get(key) ?? remembered?.get(key);
    if (kept) return { ...kept, option_values: values };
    return {
      sku: skuFor(values),
      option_values: values,
      price: fallbackPrice,
      stock: "",
      is_active: true,
      image_set_id: null,
    };
  });
}

/** Turn a saved item's variants back into editable rows.
 *
 *  A stock counter is not one of them: it has no option values to show against,
 *  and loading it into the matrix would present the seller with a nameless row
 *  to price. The flat Stock field owns that number instead. */
export function draftsFromItem(item: StoreItem): DraftVariant[] {
  return optionVariants(item.variants).map((variant) => ({
    sku: variant.sku,
    option_values: variant.option_values,
    price: String(variant.price),
    stock: variant.stock === null ? "" : String(variant.stock),
    is_active: variant.is_active,
    image_set_id: variant.image_set_id,
  }));
}

/** What the API takes. Blank stock stays blank — null means "not counted". */
export function toVariantInput(drafts: DraftVariant[]): VariantInput[] {
  return drafts.map((draft) => ({
    sku: draft.sku.trim(),
    option_values: draft.option_values,
    price: Number(draft.price),
    stock: draft.stock.trim() === "" ? null : Number(draft.stock),
    is_active: draft.is_active,
    image_set_id: draft.image_set_id,
  }));
}

/**
 * Everything wrong with the table, in the order a seller would fix it.
 *
 * Returns one message, not a list: the form shows a single notice, and a wall
 * of five complaints about one mistyped price helps nobody.
 */
export function matrixProblem(drafts: DraftVariant[]): string | null {
  if (drafts.length === 0) return null;

  const seen = new Set<string>();
  for (const draft of drafts) {
    const label = comboLabel(draft.option_values) || draft.sku;

    const sku = draft.sku.trim();
    if (sku === "") return `${label} needs a code.`;
    if (seen.has(sku)) return `Two rows share the code “${sku}”.`;
    seen.add(sku);

    const price = Number(draft.price);
    if (draft.price.trim() === "" || Number.isNaN(price)) {
      return `${label} needs a price.`;
    }
    if (price <= 0) return `${label} has to cost more than GH₵ 0.`;
    if (price > 100000) return `${label}'s price looks wrong — check it.`;

    if (draft.stock.trim() !== "") {
      const stock = Number(draft.stock);
      if (!Number.isInteger(stock) || stock < 0) {
        return `${label}'s stock has to be a whole number, or blank.`;
      }
    }
  }

  if (drafts.every((draft) => !draft.is_active)) {
    return "At least one option has to be on sale.";
  }
  return null;
}

/** The lowest price on offer — what a "from GH₵ 120" line quotes.
 *
 *  Stock counters are skipped: a flat item that counts its shelf has one
 *  variant priced exactly like the item, and quoting it as "from" would hedge a
 *  price that never varies. */
export function priceFrom(variants: Variant[]): number | null {
  const live = variants.filter(
    (variant) => variant.is_active && !variant.is_default,
  );
  return live.length === 0 ? null : Math.min(...live.map((v) => v.price));
}

/** The options a customer picks between — every variant but a stock counter. */
export function optionVariants(variants: Variant[]): Variant[] {
  return variants.filter((variant) => !variant.is_default);
}
