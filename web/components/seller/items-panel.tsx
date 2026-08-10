"use client";

import { useState } from "react";
import { Button, Field, Notice, StatusChip } from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  sellerApi,
  type StoreItem,
  type StoreItemInput,
} from "@/lib/seller-api";

const money = (n: number) => `GH₵ ${n.toFixed(2)}`;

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

  function handle(caught: unknown, fallback: string) {
    if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
    else setError(caught instanceof ApiError ? caught.message : fallback);
  }

  return (
    <section>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h2 className="text-h3 text-ink">Catalog</h2>
        <p className="text-small text-muted">
          {items.length} item{items.length === 1 ? "" : "s"}
        </p>
      </div>

      <NewItemForm token={token} onCreated={onChanged} onError={handle} />

      {error && (
        <div className="mt-5">
          <Notice tone="error">{error}</Notice>
        </div>
      )}

      {items.length === 0 ? (
        <div className="mt-6 rounded-card border border-dashed border-border px-6 py-10 text-center">
          <Icon name="package" size={26} strokeWidth={1.6} className="mx-auto text-muted" />
          <p className="mt-3 text-body font-extrabold text-ink">No items yet</p>
          <p className="mx-auto mt-1.5 max-w-[36ch] text-small text-secondary">
            Add your first item above. Customers see available items when your
            store is open.
          </p>
        </div>
      ) : (
        <ul className="mt-6 flex flex-col gap-4">
          {items.map((item) => (
            <ItemRow
              key={item.id}
              token={token}
              item={item}
              onChanged={onChanged}
              onError={handle}
            />
          ))}
        </ul>
      )}
    </section>
  );
}

function NewItemForm({
  token,
  onCreated,
  onError,
}: {
  token: string;
  onCreated: () => void;
  onError: (caught: unknown, fallback: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [price, setPrice] = useState("");
  const [description, setDescription] = useState("");
  const [busy, setBusy] = useState(false);

  const priceNum = Number(price);
  const valid = name.trim() !== "" && price.trim() !== "" && !Number.isNaN(priceNum) && priceNum >= 0;

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!valid) return;
    setBusy(true);
    try {
      const body: StoreItemInput = {
        name: name.trim(),
        price: priceNum,
        description: description.trim() === "" ? null : description.trim(),
      };
      await sellerApi.createItem(token, body);
      setName("");
      setPrice("");
      setDescription("");
      setOpen(false);
      onCreated();
    } catch (caught) {
      onError(caught, "Could not add the item.");
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <div className="mt-5">
        <Button onClick={() => setOpen(true)}>
          <Icon name="plus" size={18} strokeWidth={2.4} />
          New item
        </Button>
      </div>
    );
  }

  return (
    <form
      onSubmit={submit}
      className="mt-5 flex flex-col gap-5 rounded-card border border-border p-5"
    >
      <div className="grid gap-5 sm:grid-cols-2">
        <Field label="Name" value={name} onChange={setName} required maxLength={120} autoFocus placeholder="Jollof rice" />
        <Field label="Price (GH₵)" value={price} onChange={setPrice} required placeholder="35.00" />
      </div>
      <Field
        label="Description"
        value={description}
        onChange={setDescription}
        maxLength={2000}
        placeholder="Optional — portion size, notes…"
      />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" busy={busy} disabled={!valid}>
          Add item
        </Button>
        <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function ItemRow({
  token,
  item,
  onChanged,
  onError,
}: {
  token: string;
  item: StoreItem;
  onChanged: () => void;
  onError: (caught: unknown, fallback: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [name, setName] = useState(item.name);
  const [price, setPrice] = useState(item.price.toString());
  const [description, setDescription] = useState(item.description ?? "");
  const [busy, setBusy] = useState(false);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const priceNum = Number(price);
    if (name.trim() === "" || Number.isNaN(priceNum) || priceNum < 0) return;
    setBusy(true);
    try {
      await sellerApi.updateItem(token, item.id, {
        name: name.trim(),
        price: priceNum,
        description: description.trim() === "" ? null : description.trim(),
      });
      setEditing(false);
      onChanged();
    } catch (caught) {
      onError(caught, "Could not save the item.");
    } finally {
      setBusy(false);
    }
  }

  async function toggleAvailable() {
    setBusy(true);
    try {
      await sellerApi.updateItem(token, item.id, { is_available: !item.is_available });
      onChanged();
    } catch (caught) {
      onError(caught, "Could not update availability.");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    try {
      await sellerApi.deleteItem(token, item.id);
      onChanged();
    } catch (caught) {
      onError(caught, "Could not delete the item.");
    } finally {
      setBusy(false);
    }
  }

  if (editing) {
    return (
      <li className="rounded-card border border-border p-5">
        <form onSubmit={save} className="flex flex-col gap-5">
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label="Name" value={name} onChange={setName} required maxLength={120} />
            <Field label="Price (GH₵)" value={price} onChange={setPrice} required />
          </div>
          <Field label="Description" value={description} onChange={setDescription} maxLength={2000} />
          <div className="flex flex-wrap gap-2">
            <Button type="submit" busy={busy}>
              Save
            </Button>
            <Button type="button" variant="secondary" onClick={() => setEditing(false)}>
              Cancel
            </Button>
          </div>
        </form>
      </li>
    );
  }

  return (
    <li className="flex flex-wrap items-center justify-between gap-x-5 gap-y-3 rounded-card border border-border p-5">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <p className="truncate text-body font-semibold text-ink">{item.name}</p>
          <StatusChip tone={item.is_available ? "live" : "neutral"}>
            {item.is_available ? "Available" : "Hidden"}
          </StatusChip>
        </div>
        <p className="mt-1 text-small text-secondary">
          {money(item.price)}
          {item.description ? ` · ${item.description}` : ""}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button type="button" variant="secondary" busy={busy} onClick={toggleAvailable}>
          {item.is_available ? "Hide" : "Show"}
        </Button>
        <Button type="button" variant="secondary" onClick={() => setEditing(true)}>
          Edit
        </Button>
        {confirmDelete ? (
          <>
            <Button type="button" variant="danger" busy={busy} onClick={remove}>
              Yes, delete
            </Button>
            <Button type="button" variant="secondary" onClick={() => setConfirmDelete(false)}>
              Keep
            </Button>
          </>
        ) : (
          <Button type="button" variant="danger" onClick={() => setConfirmDelete(true)}>
            Delete
          </Button>
        )}
      </div>
    </li>
  );
}
