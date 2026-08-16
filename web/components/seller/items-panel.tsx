"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Field,
  Notice,
  QuietButton,
  Select,
  StatusChip,
  TextArea,
} from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import { ImageUploadField } from "@/components/seller/image-upload-field";
import {
  GalleryField,
  VariantEditor,
  VariantSummary,
} from "@/components/seller/variant-editor";
import {
  draftsFromItem,
  matrixProblem,
  optionVariants,
  priceFrom,
  toVariantInput,
  type DraftVariant,
} from "@/lib/variant-model";
import {
  ApiError,
  itemImageUrl,
  itemPhotoUrl,
  sellerApi,
  STORE_CATEGORIES,
  type Attribute,
  type AttributeGroup,
  type ItemAttributeSelection,
  type StoreCategory,
  type StoreItem,
  type StoreItemInput,
} from "@/lib/seller-api";

const CATEGORY_OPTIONS: readonly { value: StoreCategory | ""; label: string }[] = [
  { value: "", label: "Same as store" },
  ...STORE_CATEGORIES.map((c) => ({
    value: c,
    label: c.charAt(0).toUpperCase() + c.slice(1),
  })),
];

const money = (n: number) => `GH₵ ${n.toFixed(2)}`;

/** Shared by the create and edit forms so one price can't be valid in one place
 *  and invalid in the other. Zero is a typo, not a giveaway. */
function priceProblem(raw: string): string | null {
  const trimmed = raw.trim();
  if (trimmed === "") return "Add a price.";
  const value = Number(trimmed);
  if (Number.isNaN(value)) return "Use numbers only, like 35 or 35.50.";
  if (value <= 0) return "A price has to be more than GH₵ 0.";
  if (value > 100000) return "That price looks wrong — check it.";
  return null;
}

/** A flat item's shelf count. Blank is valid and means "don't count this" —
 *  the same rule the variant matrix applies to each of its rows. */
function stockProblem(raw: string): string | null {
  const trimmed = raw.trim();
  if (trimmed === "") return null;
  const value = Number(trimmed);
  if (!Number.isInteger(value) || value < 0) {
    return "Stock has to be a whole number, or blank if you don't count it.";
  }
  return null;
}

/** The store's catalog: list, with inline create / edit / delete. */
export function ItemsPanel({
  token,
  items,
  onChanged,
  onAuthError,
}: {
  token: string;
  items: StoreItem[];
  onChanged: () => void;
  onAuthError: () => void;
}) {
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  // The store's option vocabulary, loaded once for every form on this screen.
  // Fetched here rather than in each form so opening the fourth item's editor
  // doesn't re-fetch a list that hasn't changed.
  const [attributes, setAttributes] = useState<Attribute[]>([]);
  const [groups, setGroups] = useState<AttributeGroup[]>([]);

  const handle = useCallback(
    (caught: unknown, fallback: string) => {
      if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
      else setError(caught instanceof ApiError ? caught.message : fallback);
    },
    [onAuthError],
  );

  useEffect(() => {
    let live = true;
    Promise.all([
      sellerApi.listAttributes(token),
      sellerApi.listAttributeGroups(token),
    ])
      .then(([loadedAttributes, loadedGroups]) => {
        if (!live) return;
        setAttributes(loadedAttributes);
        setGroups(loadedGroups);
      })
      // Silent: a shop that sells flat items never needs these, and an error
      // banner about "options" on the catalog screen would be noise to them.
      .catch(() => {});
    return () => {
      live = false;
    };
  }, [token]);

  const hidden = items.filter((item) => !item.is_available).length;

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
        <p className="text-small font-bold text-ink">
          {items.length === 0
            ? "Nothing on sale yet"
            : `${items.length} item${items.length === 1 ? "" : "s"}`}
          {hidden > 0 && (
            <span className="font-semibold text-muted"> · {hidden} hidden</span>
          )}
        </p>
        {!adding && (
          <Button onClick={() => setAdding(true)}>
            <Icon name="plus" size={18} strokeWidth={2.4} />
            New item
          </Button>
        )}
      </div>

      {adding && (
        <div className="mt-5">
          <ItemForm
            attributes={attributes}
            groups={groups}
            submitLabel="Add item"
            onCancel={() => setAdding(false)}
            onSubmit={async (body) => {
              try {
                await sellerApi.createItem(token, body);
                setAdding(false);
                onChanged();
                return true;
              } catch (caught) {
                handle(caught, "Couldn't add the item. Try again.");
                return false;
              }
            }}
          />
        </div>
      )}

      {error && (
        <div className="mt-5">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      {items.length === 0 ? (
        <div className="mt-6 rounded-card border border-dashed border-border px-6 py-12 text-center">
          <Icon
            name="package"
            size={26}
            strokeWidth={1.6}
            className="mx-auto text-muted"
          />
          <p className="mt-3 text-body font-extrabold text-ink">No items yet</p>
          <p className="mx-auto mt-1.5 max-w-[38ch] text-small text-secondary">
            Add what you sell — a name and a price is enough to start. Customers
            see your available items whenever your store is open.
          </p>
        </div>
      ) : (
        <ul className="mt-5 flex flex-col gap-3">
          {items.map((item) => (
            <ItemRow
              key={item.id}
              token={token}
              item={item}
              attributes={attributes}
              groups={groups}
              onChanged={onChanged}
              onError={handle}
              onAuthError={onAuthError}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

/* ------------------------------------------------------------------ form --- */

function ItemForm({
  initial,
  attributes,
  groups,
  submitLabel,
  autoFocus = true,
  gallery,
  onSubmit,
  onCancel,
}: {
  initial?: StoreItem;
  attributes: Attribute[];
  groups: AttributeGroup[];
  submitLabel: string;
  autoFocus?: boolean;
  /** The photo gallery, which only exists once the item does — an upload needs
   *  something to attach to. Absent on the create form. */
  gallery?: React.ReactNode;
  onSubmit: (body: StoreItemInput) => Promise<boolean>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [price, setPrice] = useState(initial ? String(initial.price) : "");
  const [description, setDescription] = useState(initial?.description ?? "");
  const [category, setCategory] = useState<StoreCategory | "">(
    initial?.category ?? "",
  );
  const [selection, setSelection] = useState<ItemAttributeSelection[]>(
    initial?.attribute_selection ?? [],
  );
  const [variants, setVariants] = useState<DraftVariant[]>(
    initial ? draftsFromItem(initial) : [],
  );
  const [lowStockAt, setLowStockAt] = useState(
    String(initial?.low_stock_at ?? 5),
  );
  // A flat item's shelf count, blank when the seller doesn't count it — the
  // jollof case, and the reason this is not a required field. An item with
  // options is counted per option in the matrix below instead.
  const [stock, setStock] = useState(
    initial && !initial.has_options && initial.total_stock !== null
      ? String(initial.total_stock)
      : "",
  );
  // Options stay folded away until asked for. Most of this marketplace sells
  // one thing at one price, and a variant matrix unfurled above the Save button
  // makes the simple case look like the complicated one.
  //
  // Keyed off has_options rather than the ticked attributes: an item can carry
  // variants the editor never generated (posted straight to the API), and
  // opening those in flat mode would offer to overwrite them with one number.
  const [showOptions, setShowOptions] = useState(initial?.has_options ?? false);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (name.trim() === "") {
      setProblem("Give the item a name.");
      return;
    }
    const bad = priceProblem(price);
    if (bad) {
      setProblem(bad);
      return;
    }
    // Each mode validates only the field it is about to send. A matrix left
    // behind in state by a seller who folded the options away is not something
    // to block the save on — it isn't going anywhere.
    const modeBad = showOptions ? matrixProblem(variants) : stockProblem(stock);
    if (modeBad) {
      setProblem(modeBad);
      return;
    }
    setProblem(null);
    setBusy(true);
    const ok = await onSubmit({
      name: name.trim(),
      price: Number(price.trim()),
      description: description.trim() === "" ? null : description.trim(),
      category: category === "" ? null : category,
      low_stock_at: Number(lowStockAt) || 0,
      // Always sent on an edit — including as empty lists, which is how a
      // seller removes the options from an item that no longer has any.
      attribute_selection: selection,
      // Empty in flat mode, which is how a seller takes the options back off an
      // item — and what leaves the stock counter as the only variant.
      variants: showOptions ? toVariantInput(variants) : [],
      // Only in the flat case. With options the count belongs to each one, and
      // the API refuses an item-level count alongside them — including a null,
      // which would read as "stop counting" for a matrix that isn't the flat
      // counter. The variants above already clear it on the way in.
      ...(showOptions
        ? {}
        : { stock: stock.trim() === "" ? null : Number(stock.trim()) }),
    });
    setBusy(false);
    if (ok && !initial) {
      setName("");
      setPrice("");
      setDescription("");
      setCategory("");
      setSelection([]);
      setVariants([]);
      setStock("");
      setShowOptions(false);
    }
  }

  return (
    <form
      onSubmit={submit}
      className="flex flex-col gap-5 rounded-card border border-border p-5"
    >
      <div className="grid gap-5 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <Field
          label="Name"
          value={name}
          onChange={setName}
          required
          maxLength={120}
          autoFocus={autoFocus}
          placeholder="Jollof rice"
        />
        <Field
          label="Price (GH₵)"
          value={price}
          onChange={setPrice}
          required
          // The keypad matters more here than anywhere else on the page: this
          // is a number typed on a phone, over and over.
          inputMode="decimal"
          placeholder="35.00"
        />
      </div>
      <TextArea
        label="Description"
        value={description}
        onChange={setDescription}
        rows={2}
        maxLength={2000}
        placeholder="Optional — portion size, what comes with it…"
      />

      <Select
        label="Category"
        hint="Optional — defaults to your store's category."
        value={category}
        options={CATEGORY_OPTIONS}
        onChange={setCategory}
      />

      <div className="border-t border-divider pt-5">
        {showOptions ? (
          <>
            <VariantEditor
              attributes={attributes}
              groups={groups}
              imageSets={initial?.image_sets ?? []}
              selection={selection}
              variants={variants}
              itemPrice={price}
              onChange={(next) => {
                setSelection(next.selection);
                setVariants(next.variants);
              }}
            />
            {variants.some((variant) => variant.stock.trim() !== "") && (
              <div className="mt-5 max-w-[16rem]">
                <Field
                  label="Warn me at"
                  hint="Flagged on the overview at or below this."
                  value={lowStockAt}
                  onChange={setLowStockAt}
                  inputMode="numeric"
                />
              </div>
            )}
            {selection.length === 0 && (
              <div className="mt-3">
                <QuietButton onClick={() => setShowOptions(false)}>
                  Never mind — one price is fine
                </QuietButton>
              </div>
            )}
          </>
        ) : (
          <div className="flex flex-col gap-5">
            {/* Counting is opt-in, and blank is the default for a reason: a
                kitchen doesn't count plates of jollof, a phone shop counts
                every handset. Neither should be made to work the other's way. */}
            <div className="grid gap-5 sm:grid-cols-2">
              <Field
                label="Stock"
                hint="Leave blank if you don't count it."
                value={stock}
                onChange={setStock}
                inputMode="numeric"
                placeholder="—"
              />
              {stock.trim() !== "" && (
                <Field
                  label="Warn me at"
                  hint="Flagged on the overview at or below this."
                  value={lowStockAt}
                  onChange={setLowStockAt}
                  inputMode="numeric"
                />
              )}
            </div>
            <div>
              <QuietButton onClick={() => setShowOptions(true)}>
                <Icon name="plus" size={17} strokeWidth={2.4} />
                Sell this in sizes, colours or portions
              </QuietButton>
            </div>
          </div>
        )}
      </div>

      {gallery && <div className="border-t border-divider pt-5">{gallery}</div>}

      {problem && <Notice tone="error">{problem}</Notice>}

      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={busy}>
          {submitLabel}
        </Button>
        <QuietButton onClick={onCancel}>Cancel</QuietButton>
      </div>
    </form>
  );
}

/* ------------------------------------------------------------------- row --- */

function ItemRow({
  token,
  item,
  attributes,
  groups,
  onChanged,
  onError,
  onAuthError,
}: {
  token: string;
  item: StoreItem;
  attributes: Attribute[];
  groups: AttributeGroup[];
  onChanged: () => void;
  onError: (caught: unknown, fallback: string) => void;
  onAuthError: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [running, setRunning] = useState<"visibility" | "delete" | null>(null);
  const [uploading, setUploading] = useState(false);

  async function addPhoto(file: File, setId: string | null, label: string) {
    setUploading(true);
    try {
      await sellerApi.addItemImage(token, item.id, file, { setId, label });
      onChanged();
    } catch (caught) {
      onError(caught, "Couldn't add that photo.");
    } finally {
      setUploading(false);
    }
  }

  async function removePhoto(imageId: string) {
    setUploading(true);
    try {
      await sellerApi.deleteItemImage(token, item.id, imageId);
      onChanged();
    } catch (caught) {
      onError(caught, "Couldn't remove that photo.");
    } finally {
      setUploading(false);
    }
  }

  async function toggleAvailable() {
    setRunning("visibility");
    try {
      await sellerApi.updateItem(token, item.id, {
        is_available: !item.is_available,
      });
      onChanged();
    } catch (caught) {
      onError(caught, "Couldn't change whether that item is showing.");
    } finally {
      setRunning(null);
    }
  }

  async function remove() {
    setRunning("delete");
    try {
      await sellerApi.deleteItem(token, item.id);
      onChanged();
    } catch (caught) {
      onError(caught, "Couldn't delete the item.");
      setRunning(null);
    }
  }

  if (editing) {
    return (
      <li>
        <ItemForm
          initial={item}
          attributes={attributes}
          groups={groups}
          submitLabel="Save"
          gallery={
            <GalleryField
              sets={item.image_sets}
              onAdd={addPhoto}
              onRemove={removePhoto}
              imageUrl={itemImageUrl}
              busy={uploading}
            />
          }
          onCancel={() => setEditing(false)}
          onSubmit={async (body) => {
            try {
              await sellerApi.updateItem(token, item.id, body);
              setEditing(false);
              onChanged();
              return true;
            } catch (caught) {
              onError(caught, "Couldn't save the item.");
              return false;
            }
          }}
        />
      </li>
    );
  }

  return (
    <li
      // Two columns, not a wrapping flex row: with `flex-wrap` a long
      // description reflowed the row and dragged Delete from the right edge to
      // the left, so the destructive control sat somewhere different on every
      // row. The action column is now fixed to the right at every length.
      className={`grid grid-cols-1 gap-x-5 gap-y-3 rounded-card border p-5 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center ${
        item.is_available ? "border-border bg-surface" : "border-divider bg-softer"
      }`}
    >
      <div className="min-w-0">
        <div className="flex items-center justify-between gap-4">
          <span className="flex min-w-0 items-center gap-2">
            <span className="min-w-0 truncate text-body font-semibold text-ink">
              {item.name}
            </span>
            {!item.is_available && (
              <StatusChip tone="neutral">Hidden</StatusChip>
            )}
          </span>
          {/* Right-aligned so every price in the catalog lands on one column —
              this is the number a seller scans the list for, and it was set at
              caption size in the muted grey, mid-sentence before the
              description. */}
          <span className="flex-none text-body font-bold text-ink tabular-nums">
            {/* With options the prices differ, so the one number shown is the
                cheapest — the same "from" price the shop screen quotes. */}
            {item.has_options && priceFrom(item.variants) !== null
              ? `from ${money(priceFrom(item.variants)!)}`
              : money(item.price)}
          </span>
        </div>
        {(item.has_options || item.total_stock !== null) && (
          <p className="mt-1">
            <VariantSummary
              count={optionVariants(item.variants).length}
              stock={item.total_stock}
            />
          </p>
        )}
        {item.description && (
          <p className="mt-1 line-clamp-2 text-small text-secondary">
            {item.description}
          </p>
        )}
        <div className="mt-3">
          <ImageUploadField
            label="Photo"
            hint="Shown in the shop and search. JPG, PNG or WebP."
            currentUrl={item.photo_path ? itemPhotoUrl(item.id) : null}
            onUpload={async (file) => {
              await sellerApi.uploadItemPhoto(token, item.id, file);
              onChanged();
            }}
            onAuthError={onAuthError}
          />
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1 sm:flex-nowrap sm:justify-self-end">
        {confirmDelete ? (
          <>
            <p className="mr-1 text-small font-semibold text-ink">Delete it?</p>
            <Button
              type="button"
              variant="danger"
              busy={running === "delete"}
              onClick={remove}
            >
              Yes, delete
            </Button>
            <QuietButton onClick={() => setConfirmDelete(false)}>Keep</QuietButton>
          </>
        ) : (
          <>
            <Button
              type="button"
              variant="secondary"
              busy={running === "visibility"}
              disabled={running !== null}
              onClick={toggleAvailable}
            >
              {item.is_available ? "Hide" : "Show"}
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={running !== null}
              onClick={() => setEditing(true)}
            >
              Edit
            </Button>
            <QuietButton
              tone="danger"
              disabled={running !== null}
              aria-label={`Delete ${item.name}`}
              onClick={() => setConfirmDelete(true)}
            >
              Delete
            </QuietButton>
          </>
        )}
      </div>
    </li>
  );
}
