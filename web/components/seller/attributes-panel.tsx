"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Button,
  Field,
  Notice,
  QuietButton,
  Select,
} from "@/components/developers/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  ATTRIBUTE_TYPES,
  sellerApi,
  type Attribute,
  type AttributeGroup,
  type AttributeType,
} from "@/lib/seller-api";

/** A small set of named colours covers most of what a shop sells; anything
 *  else falls through to the raw value, which browsers accept as a CSS colour
 *  when it happens to be one, and which the swatch simply won't paint when it
 *  isn't — the written value beside it is what carries the meaning either way. */
const SWATCHES: Record<string, string> = {
  black: "#0a0a0a",
  white: "#ffffff",
  red: "#c0392b",
  blue: "#2c5aa0",
  green: "#2e7d32",
  yellow: "#f2c200",
  orange: "#e08a2b",
  purple: "#7b4397",
  pink: "#e79ec1",
  brown: "#7a4b2b",
  grey: "#808080",
  gray: "#808080",
  navy: "#1f2d5a",
  beige: "#e8ddca",
  gold: "#c8a24d",
  kente: "#e0a125",
};

const swatch = (value: string) => SWATCHES[value.trim().toLowerCase()] ?? value;

const TYPE_OPTIONS = ATTRIBUTE_TYPES.map((type) => ({
  value: type.value,
  label: type.label,
}));

/**
 * The store's own option sets, and the groups that bundle them.
 *
 * This is the vocabulary an item's variants are generated from: define "Size"
 * once with S/M/L, and every shirt in the shop ticks values off that list
 * rather than retyping them. Store-scoped on purpose — a pharmacy's "Strength"
 * and a boutique's "Size" have nothing to say to each other.
 *
 * Deliberately not required. A shop that sells one jollof at one price never
 * has to open this screen; it exists for the shops that don't.
 */
export function AttributesPanel({
  token,
  onAuthError,
}: {
  token: string;
  onAuthError: () => void;
}) {
  const [attributes, setAttributes] = useState<Attribute[]>([]);
  const [groups, setGroups] = useState<AttributeGroup[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState<"attribute" | "group" | null>(null);

  const handle = useCallback(
    (caught: unknown, fallback: string) => {
      if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
      else setError(caught instanceof ApiError ? caught.message : fallback);
    },
    [onAuthError],
  );

  const load = useCallback(async () => {
    try {
      const [loadedAttributes, loadedGroups] = await Promise.all([
        sellerApi.listAttributes(token),
        sellerApi.listAttributeGroups(token),
      ]);
      setAttributes(loadedAttributes);
      setGroups(loadedGroups);
      setError(null);
    } catch (caught) {
      handle(caught, "Couldn't load your options.");
    } finally {
      setLoading(false);
    }
  }, [token, handle]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading) {
    return (
      <div className="h-40 rounded-card border border-border" aria-hidden="true">
        <p className="sr-only" role="status">
          Loading your options…
        </p>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      {attributes.length === 0 && adding === null ? (
        <Empty onStart={() => setAdding("attribute")} />
      ) : (
        <>
          <section>
            <Header
              title="Options"
              count={attributes.length}
              action={
                adding === null && (
                  <Button onClick={() => setAdding("attribute")}>
                    <Icon name="plus" size={18} strokeWidth={2.4} />
                    New option
                  </Button>
                )
              }
            />

            {adding === "attribute" && (
              <div className="mt-4">
                <AttributeForm
                  submitLabel="Add option"
                  onCancel={() => setAdding(null)}
                  onSubmit={async (body) => {
                    try {
                      await sellerApi.createAttribute(token, body);
                      setAdding(null);
                      await load();
                      return true;
                    } catch (caught) {
                      handle(caught, "Couldn't add that option.");
                      return false;
                    }
                  }}
                />
              </div>
            )}

            {attributes.length > 0 && (
              <ul className="mt-4 flex flex-col gap-3">
                {attributes.map((attribute) => (
                  <AttributeRow
                    key={attribute.id}
                    token={token}
                    attribute={attribute}
                    onChanged={load}
                    onError={handle}
                  />
                ))}
              </ul>
            )}
          </section>

          <section>
            <Header
              title="Groups"
              count={groups.length}
              action={
                adding === null &&
                attributes.length > 0 && (
                  <Button variant="secondary" onClick={() => setAdding("group")}>
                    <Icon name="plus" size={18} strokeWidth={2.4} />
                    New group
                  </Button>
                )
              }
            />
            <p className="mt-1 max-w-[60ch] text-small text-secondary">
              A shortcut for the item editor: bundle the options that always go
              together, and picking the group ticks all of them at once.
            </p>

            {adding === "group" && (
              <div className="mt-4">
                <GroupForm
                  attributes={attributes}
                  submitLabel="Add group"
                  onCancel={() => setAdding(null)}
                  onSubmit={async (body) => {
                    try {
                      await sellerApi.createAttributeGroup(token, body);
                      setAdding(null);
                      await load();
                      return true;
                    } catch (caught) {
                      handle(caught, "Couldn't add that group.");
                      return false;
                    }
                  }}
                />
              </div>
            )}

            {groups.length === 0 ? (
              <p className="mt-4 rounded-card border border-dashed border-border px-5 py-6 text-small text-muted">
                No groups yet.
              </p>
            ) : (
              <ul className="mt-4 flex flex-col gap-3">
                {groups.map((group) => (
                  <GroupRow
                    key={group.id}
                    token={token}
                    group={group}
                    attributes={attributes}
                    onChanged={load}
                    onError={handle}
                  />
                ))}
              </ul>
            )}
          </section>
        </>
      )}

      {error && <Notice tone="error">{error}</Notice>}
    </div>
  );
}

/* ------------------------------------------------------------- pieces --- */

function Header({
  title,
  count,
  action,
}: {
  title: string;
  count: number;
  action: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-3">
      <h3 className="text-small font-bold text-ink">
        {title}
        <span className="ml-2 font-semibold text-muted">{count}</span>
      </h3>
      {action}
    </div>
  );
}

function Empty({ onStart }: { onStart: () => void }) {
  return (
    <div className="rounded-card border border-dashed border-border px-6 py-12 text-center">
      <Icon
        name="grid"
        size={26}
        strokeWidth={1.6}
        className="mx-auto text-muted"
      />
      <p className="mt-3 text-body font-extrabold text-ink">
        No options set up
      </p>
      <p className="mx-auto mt-1.5 max-w-[46ch] text-small text-secondary">
        Set these up if what you sell comes in more than one of something —
        sizes, colours, portions. Define it once here and every item ticks its
        values off the list.
      </p>
      <div className="mt-5 flex justify-center">
        <Button onClick={onStart}>
          <Icon name="plus" size={18} strokeWidth={2.4} />
          New option
        </Button>
      </div>
    </div>
  );
}

/* --------------------------------------------------------- attributes --- */

function AttributeForm({
  initial,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  initial?: Attribute;
  submitLabel: string;
  onSubmit: (body: {
    name: string;
    type: AttributeType;
    options: string[];
  }) => Promise<boolean>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [type, setType] = useState<AttributeType>(initial?.type ?? "select");
  const [options, setOptions] = useState<string[]>(initial?.options ?? []);
  const [draft, setDraft] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function addDraft() {
    const value = draft.trim();
    if (value && !options.includes(value)) setOptions([...options, value]);
    setDraft("");
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (name.trim() === "") {
      setProblem("Give it a name — Size, Colour, Portion.");
      return;
    }
    // The value in the box counts. Typing "L" and pressing Add is the single
    // most likely way to lose a value, and it costs nothing to keep it.
    const pending = draft.trim();
    const finalOptions =
      pending && !options.includes(pending) ? [...options, pending] : options;
    if (type !== "text" && finalOptions.length === 0) {
      setProblem("Add at least one value.");
      return;
    }
    setProblem(null);
    setBusy(true);
    const ok = await onSubmit({ name: name.trim(), type, options: finalOptions });
    setBusy(false);
    if (ok && !initial) {
      setName("");
      setOptions([]);
      setDraft("");
    }
  }

  return (
    <form
      onSubmit={submit}
      className="flex flex-col gap-5 rounded-card border border-border p-5"
    >
      <div className="grid gap-5 sm:grid-cols-2">
        <Field
          label="Name"
          value={name}
          onChange={setName}
          required
          maxLength={60}
          autoFocus
          placeholder="Size"
        />
        <Select
          label="Kind"
          hint="Only changes how the values are shown."
          value={type}
          options={TYPE_OPTIONS}
          onChange={(next) => setType(next as AttributeType)}
        />
      </div>

      {type !== "text" && (
        <div>
          <div className="flex items-end gap-2">
            <div className="grow">
              <Field
                label="Values"
                hint="One at a time. Press Enter after each."
                value={draft}
                onChange={setDraft}
                maxLength={60}
                placeholder="Small"
                onKeyDown={(event) => {
                  if (event.key !== "Enter") return;
                  // Enter adds a value; it must not submit the whole form
                  // half-filled.
                  event.preventDefault();
                  addDraft();
                }}
              />
            </div>
            <Button type="button" variant="secondary" onClick={addDraft}>
              Add
            </Button>
          </div>

          {options.length > 0 && (
            <ul className="mt-3 flex flex-wrap gap-2">
              {options.map((option) => (
                <li key={option}>
                  <span className="inline-flex items-center gap-2 rounded-field border border-border py-1.5 pl-2.5 pr-1.5 text-small font-semibold text-ink">
                    {type === "color" && (
                      <span
                        aria-hidden="true"
                        className="h-3.5 w-3.5 flex-none rounded-full border border-divider"
                        style={{ background: swatch(option) }}
                      />
                    )}
                    {option}
                    <button
                      type="button"
                      aria-label={`Remove ${option}`}
                      onClick={() =>
                        setOptions(options.filter((value) => value !== option))
                      }
                      className="grid h-6 w-6 place-items-center rounded-full text-muted transition-colors duration-150 hover:bg-soft hover:text-ink"
                    >
                      <Icon name="x" size={12} strokeWidth={2.6} />
                    </button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}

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

function AttributeRow({
  token,
  attribute,
  onChanged,
  onError,
}: {
  token: string;
  attribute: Attribute;
  onChanged: () => Promise<void>;
  onError: (caught: unknown, fallback: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  if (editing) {
    return (
      <li>
        <AttributeForm
          initial={attribute}
          submitLabel="Save"
          onCancel={() => setEditing(false)}
          onSubmit={async (body) => {
            try {
              await sellerApi.updateAttribute(token, attribute.id, body);
              setEditing(false);
              await onChanged();
              return true;
            } catch (caught) {
              onError(caught, "Couldn't save that option.");
              return false;
            }
          }}
        />
      </li>
    );
  }

  return (
    <li className="grid grid-cols-1 gap-x-5 gap-y-3 rounded-card border border-border bg-surface p-5 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
      <div className="min-w-0">
        <span className="flex flex-wrap items-center gap-2">
          <span className="text-body font-semibold text-ink">
            {attribute.name}
          </span>
          <span className="text-micro font-bold uppercase tracking-[0.04em] text-muted">
            {ATTRIBUTE_TYPES.find((t) => t.value === attribute.type)?.label}
          </span>
        </span>
        {attribute.options.length > 0 ? (
          <ul className="mt-2 flex flex-wrap gap-1.5">
            {attribute.options.map((option) => (
              <li
                key={option}
                className="inline-flex items-center gap-1.5 rounded-field border border-divider px-2 py-1 text-small text-secondary"
              >
                {attribute.type === "color" && (
                  <span
                    aria-hidden="true"
                    className="h-3 w-3 flex-none rounded-full border border-divider"
                    style={{ background: swatch(option) }}
                  />
                )}
                {option}
              </li>
            ))}
          </ul>
        ) : (
          <p className="mt-1.5 text-small text-muted">
            Typed in per item — no fixed list.
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-1 sm:flex-nowrap sm:justify-self-end">
        {confirming ? (
          <>
            <p className="mr-1 text-small font-semibold text-ink">Delete it?</p>
            <Button
              variant="danger"
              busy={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await sellerApi.deleteAttribute(token, attribute.id);
                  await onChanged();
                } catch (caught) {
                  onError(caught, "Couldn't delete that option.");
                  setBusy(false);
                }
              }}
            >
              Yes, delete
            </Button>
            <QuietButton onClick={() => setConfirming(false)}>Keep</QuietButton>
          </>
        ) : (
          <>
            <Button variant="secondary" onClick={() => setEditing(true)}>
              Edit
            </Button>
            <QuietButton
              tone="danger"
              aria-label={`Delete ${attribute.name}`}
              onClick={() => setConfirming(true)}
            >
              Delete
            </QuietButton>
          </>
        )}
      </div>
    </li>
  );
}

/* ------------------------------------------------------------- groups --- */

function GroupForm({
  initial,
  attributes,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  initial?: AttributeGroup;
  attributes: Attribute[];
  submitLabel: string;
  onSubmit: (body: {
    name: string;
    attribute_ids: string[];
  }) => Promise<boolean>;
  onCancel: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [picked, setPicked] = useState<string[]>(
    initial?.attributes.map((attribute) => attribute.id) ?? [],
  );
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (name.trim() === "") {
      setProblem("Give the group a name.");
      return;
    }
    setProblem(null);
    setBusy(true);
    const ok = await onSubmit({ name: name.trim(), attribute_ids: picked });
    setBusy(false);
    if (ok && !initial) {
      setName("");
      setPicked([]);
    }
  }

  return (
    <form
      onSubmit={submit}
      className="flex flex-col gap-5 rounded-card border border-border p-5"
    >
      <Field
        label="Name"
        value={name}
        onChange={setName}
        required
        maxLength={60}
        autoFocus
        placeholder="Clothing"
      />

      <fieldset className="min-w-0">
        <legend className="text-small font-bold text-ink">
          Options in this group
        </legend>
        <ul className="mt-2.5 flex flex-col gap-1">
          {attributes.map((attribute) => {
            const on = picked.includes(attribute.id);
            return (
              <li key={attribute.id}>
                <label className="flex cursor-pointer items-center gap-3 rounded-field px-2.5 py-2.5 transition-colors duration-150 hover:bg-soft">
                  <input
                    type="checkbox"
                    checked={on}
                    onChange={() =>
                      setPicked(
                        on
                          ? picked.filter((id) => id !== attribute.id)
                          : [...picked, attribute.id],
                      )
                    }
                    className="h-[18px] w-[18px] flex-none accent-[var(--color-signal)]"
                  />
                  <span className="min-w-0 grow truncate text-small font-semibold text-ink">
                    {attribute.name}
                  </span>
                  <span className="flex-none text-micro font-semibold text-muted">
                    {attribute.options.length} value
                    {attribute.options.length === 1 ? "" : "s"}
                  </span>
                </label>
              </li>
            );
          })}
        </ul>
      </fieldset>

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

function GroupRow({
  token,
  group,
  attributes,
  onChanged,
  onError,
}: {
  token: string;
  group: AttributeGroup;
  attributes: Attribute[];
  onChanged: () => Promise<void>;
  onError: (caught: unknown, fallback: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  if (editing) {
    return (
      <li>
        <GroupForm
          initial={group}
          attributes={attributes}
          submitLabel="Save"
          onCancel={() => setEditing(false)}
          onSubmit={async (body) => {
            try {
              await sellerApi.updateAttributeGroup(token, group.id, body);
              setEditing(false);
              await onChanged();
              return true;
            } catch (caught) {
              onError(caught, "Couldn't save that group.");
              return false;
            }
          }}
        />
      </li>
    );
  }

  return (
    <li className="grid grid-cols-1 gap-x-5 gap-y-3 rounded-card border border-border bg-surface p-5 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center">
      <div className="min-w-0">
        <span className="text-body font-semibold text-ink">{group.name}</span>
        <p className="mt-1 text-small text-secondary">
          {group.attributes.length === 0
            ? "No options in it yet."
            : group.attributes.map((a) => a.name).join(" · ")}
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-1 sm:flex-nowrap sm:justify-self-end">
        {confirming ? (
          <>
            <p className="mr-1 text-small font-semibold text-ink">Delete it?</p>
            <Button
              variant="danger"
              busy={busy}
              onClick={async () => {
                setBusy(true);
                try {
                  await sellerApi.deleteAttributeGroup(token, group.id);
                  await onChanged();
                } catch (caught) {
                  onError(caught, "Couldn't delete that group.");
                  setBusy(false);
                }
              }}
            >
              Yes, delete
            </Button>
            <QuietButton onClick={() => setConfirming(false)}>Keep</QuietButton>
          </>
        ) : (
          <>
            <Button variant="secondary" onClick={() => setEditing(true)}>
              Edit
            </Button>
            <QuietButton
              tone="danger"
              aria-label={`Delete ${group.name}`}
              onClick={() => setConfirming(true)}
            >
              Delete
            </QuietButton>
          </>
        )}
      </div>
    </li>
  );
}
