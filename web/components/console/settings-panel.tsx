"use client";

import { useCallback, useEffect, useId, useMemo, useState } from "react";
import { Button, Notice } from "@/components/ui";
import {
  ConfirmAction,
  Panel,
  RefreshButton,
  Toggle,
  UpdatedStamp,
  relativeTime,
} from "@/components/console/ui";
import {
  SECTIONS,
  consequenceOf,
  type Field,
  type SettingKey,
} from "@/components/console/settings-fields";
import {
  ApiError,
  type TenantSettings,
  type TenantSettingsChange,
  type TenantSettingsUpdate,
} from "@/lib/admin-api";

/** What a field holds while it's being edited: text for numbers, bool for toggles. */
type Draft = Record<SettingKey, string | boolean | null>;

/**
 * The platform's operating controls.
 *
 * These are not environment variables. The server seeds each one from the
 * environment the first time it reads the settings row and ignores it after
 * that, so this panel is where they actually live — and every save is live
 * platform-wide on the next request, with no deploy and no rollback but another
 * save. That is the whole reason for the confirm-gates and the change log:
 * there is no commit behind any of this.
 *
 * The form is generated from `settings-fields.ts` rather than written out. With
 * this many inputs, hand-building each one is how a missing bound or a stale
 * label gets in.
 */
/**
 * Where the settings come from and go to.
 *
 * Injected rather than imported, because this one form now serves two
 * consoles with two different locks: our operations console reads through
 * `adminApi` with a shared `X-Admin-Key`, and a fleet's own console reads
 * through the cookie-authenticated proxy. The *form* has no reason to differ —
 * it is the same 27 fields, the same bounds, the same confirm-gating — and two
 * copies of it would be two places for a bound to drift away from the server's.
 */
export type SettingsSource = {
  read: () => Promise<TenantSettings>;
  update: (patch: Partial<TenantSettings>) => Promise<TenantSettings>;
  history: () => Promise<TenantSettingsChange[]>;
};

export function SettingsPanel({
  source,
  onAuthError,
  onSaved,
}: {
  source: SettingsSource;
  onAuthError: () => void;
  onSaved?: (settings: TenantSettings) => void;
}) {
  const [saved, setSaved] = useState<TenantSettings | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [history, setHistory] = useState<TenantSettingsChange[]>([]);
  const [readAt, setReadAt] = useState<Date | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [armed, setArmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const apply = useCallback((settings: TenantSettings) => {
    setSaved(settings);
    setDraft(toDraft(settings));
    setReadAt(new Date());
  }, []);

  const load = useCallback(
    async ({ keepEdits }: { keepEdits: boolean } = { keepEdits: false }) => {
      setBusy(true);
      try {
        const [next, log] = await Promise.all([
          source.read(),
          source.history(),
        ]);
        setHistory(log);
        // A background re-read must never overwrite something half-typed.
        if (keepEdits) {
          setSaved(next);
          setReadAt(new Date());
        } else {
          apply(next);
        }
        setError(null);
      } catch (caught) {
        if (caught instanceof ApiError && caught.status === 403) return onAuthError();
        setError(
          caught instanceof ApiError ? caught.message : "Could not load the settings.",
        );
      } finally {
        setBusy(false);
        setLoading(false);
      }
    },
    [source, apply, onAuthError],
  );

  useEffect(() => {
    load();
  }, [load]);

  // One shared admin key means two operators is the normal case. Re-read on
  // focus so a console left open since morning can't silently revert someone.
  useEffect(() => {
    function onFocus() {
      load({ keepEdits: true });
    }
    window.addEventListener("focus", onFocus);
    return () => window.removeEventListener("focus", onFocus);
  }, [load]);

  const { changed, invalid, patch } = useMemo(
    () => diff(saved, draft),
    [saved, draft],
  );

  const consequences = useMemo(() => {
    if (!saved || !draft) return [];
    return changed
      .map((key) => consequenceOf(key, saved, draft))
      .filter((c): c is string => c !== null);
  }, [changed, saved, draft]);

  // Drop the armed confirm the moment the thing being confirmed changes.
  useEffect(() => {
    setArmed(false);
  }, [draft]);

  function set(key: SettingKey, value: string | boolean | null) {
    setDraft((current) => (current ? { ...current, [key]: value } : current));
    setDone(null);
  }

  function reset() {
    if (saved) apply(saved);
    setError(null);
  }

  async function save() {
    if (invalid.length > 0) return;
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const next = await source.update(patch);
      apply(next);
      setArmed(false);
      onSaved?.(next);
      setDone(
        `Saved. ${changed.length} setting${changed.length === 1 ? "" : "s"} ` +
          "now live across the platform.",
      );
      setHistory(await source.history());
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(
        caught instanceof ApiError ? caught.message : "Could not save the settings.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (loading || !saved || !draft) {
    return (
      <p className="py-12 text-center text-small text-muted" role="status">
        Loading the platform settings…
      </p>
    );
  }

  const dirty = changed.length > 0;
  const blocked = invalid.length > 0;

  return (
    <form
      className="flex flex-col gap-5"
      // `validate` in this form is ours, not the browser's. Native validation
      // treats `min` as the step base, so a field with min=0.1 and step=0.5
      // calls a stored 2 a step mismatch — and silently refuses to submit the
      // whole form, with no event and nothing on screen. One authority for
      // what's valid, and it's the one that can explain itself.
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (!dirty || blocked) return;
        // Enter is a shortcut for reaching the button, not for skipping the
        // confirm it would arm.
        if (consequences.length > 0) setArmed(true);
        else save();
      }}
    >
      {error && <Notice tone="error">{error}</Notice>}
      {done && !dirty && <Notice tone="success">{done}</Notice>}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="measure text-small text-secondary">
          Stored on the server, not in a config file. Every change takes effect
          platform-wide on the next request.
        </p>
        <div className="flex items-center gap-3">
          <UpdatedStamp at={readAt} />
          <RefreshButton
            onRefresh={() => load({ keepEdits: dirty })}
            busy={busy}
            label="Re-read the platform settings"
          />
        </div>
      </div>

      {SECTIONS.map((section) => (
        <Panel
          key={section.id}
          title={section.title}
          description={section.description}
        >
          <div className="flex flex-col gap-6">
            {section.fields.map((field) => (
              <FieldInput
                key={field.key}
                field={field}
                value={draft[field.key]}
                savedValue={saved[field.key]}
                onChange={(value) => set(field.key, value)}
                // The one switch the server can override: production enforces
                // verification whatever this says, so say so rather than
                // letting someone believe they turned it off.
                overridden={
                  field.key === "require_rider_verification" &&
                  saved.verification_enforced &&
                  !saved.require_rider_verification
                }
              />
            ))}
          </div>
        </Panel>
      ))}

      {/* The save bar sticks to the bottom: with six panels the button is
          otherwise a scroll away from whatever was just typed. */}
      <div className="sticky bottom-0 -mx-1 rounded-card border border-border bg-surface/95 p-4 backdrop-blur supports-[backdrop-filter]:bg-surface/80">
        {blocked && (
          <p role="alert" className="mb-3 text-small font-semibold text-[#a3211e]">
            {invalid[0].message}
          </p>
        )}
        <div className="flex flex-wrap items-center gap-3">
          {consequences.length > 0 ? (
            <ConfirmAction
              label={saveLabel(changed.length)}
              tone="danger"
              confirmLabel={`Yes, save ${changed.length} change${
                changed.length === 1 ? "" : "s"
              }`}
              consequence={
                consequences.length === 1 ? (
                  consequences[0]
                ) : (
                  <span>
                    {consequences.map((c) => (
                      <span key={c} className="block first:mt-0 mt-1.5">
                        {c}
                      </span>
                    ))}
                  </span>
                )
              }
              busy={busy}
              disabled={!dirty || blocked}
              armed={armed}
              onArmedChange={setArmed}
              onConfirm={save}
            />
          ) : (
            <Button type="submit" busy={busy} disabled={!dirty || blocked}>
              {saveLabel(changed.length)}
            </Button>
          )}
          {dirty && !armed && (
            <button
              type="button"
              onClick={reset}
              className="px-3 py-3 text-small font-bold text-secondary transition-colors hover:text-ink"
            >
              Discard
            </button>
          )}
        </div>
      </div>

      <ChangeLog entries={history} />
    </form>
  );
}

function saveLabel(count: number): string {
  if (count === 0) return "Save changes";
  return `Save ${count} change${count === 1 ? "" : "s"}`;
}

// --- One field ------------------------------------------------------------

function FieldInput({
  field,
  value,
  savedValue,
  onChange,
  overridden,
}: {
  field: Field;
  value: string | boolean | null;
  savedValue: string | number | boolean | null;
  onChange: (value: string | boolean | null) => void;
  overridden?: boolean;
}) {
  const id = useId();
  const hintId = `${id}-hint`;
  const changed = value !== toDraftValue(savedValue);

  if (field.kind === "toggle") {
    return (
      <div className={changed ? "border-l-2 border-signal pl-4 -ml-[18px]" : undefined}>
        <Toggle
          checked={value === true}
          onChange={onChange}
          label={field.label}
          hint={
            overridden
              ? `${field.hint} Production overrides this — verification stays on there whatever this switch says.`
              : field.hint
          }
        />
      </div>
    );
  }

  const text = typeof value === "string" ? value : "";
  const error = validate(field, text);

  return (
    <div className={changed ? "border-l-2 border-signal pl-4 -ml-[18px]" : undefined}>
      <label
        htmlFor={id}
        className="block text-small font-bold tracking-label text-ink"
      >
        {field.label}
      </label>
      <div className="relative mt-2 max-w-sm">
        {field.kind === "number" && field.unit && (
          <span
            aria-hidden="true"
            className={`pointer-events-none absolute top-1/2 -translate-y-1/2 text-body font-bold text-muted ${
              field.unitSide === "right" ? "right-4" : "left-4"
            }`}
          >
            {field.unit}
          </span>
        )}
        <input
          id={id}
          type={field.kind === "number" ? "number" : "text"}
          inputMode={field.kind === "number" ? "decimal" : undefined}
          value={text}
          step={field.kind === "number" ? field.step : undefined}
          min={field.kind === "number" ? field.min : undefined}
          max={field.kind === "number" ? field.max : undefined}
          maxLength={field.kind === "country" ? 2 : undefined}
          placeholder={
            field.kind === "country"
              ? "worldwide"
              : field.kind === "number" && field.nullable
                ? "not set"
                : undefined
          }
          onChange={(e) =>
            onChange(
              field.kind === "country"
                ? e.target.value.trim().toLowerCase()
                : e.target.value,
            )
          }
          // A stray scroll over a focused number input must not change a
          // platform-wide value.
          onWheel={(e) => e.currentTarget.blur()}
          aria-describedby={hintId}
          aria-invalid={error ? true : undefined}
          className={`h-12 w-full rounded-field border bg-surface text-body text-ink transition-colors duration-150 hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2 ${
            error ? "border-[#f0cfce]" : "border-border"
          } ${
            field.kind === "number" && field.unit && field.unitSide !== "right"
              ? "pl-16 pr-4"
              : field.kind === "number" && field.unit
                ? "pl-4 pr-16"
                : "px-4"
          }`}
        />
      </div>
      <p
        id={hintId}
        className={`mt-1.5 text-micro ${error ? "font-semibold text-[#a3211e]" : "text-secondary"}`}
      >
        {error ?? field.hint}
      </p>
    </div>
  );
}

// --- The change log -------------------------------------------------------

function ChangeLog({ entries }: { entries: TenantSettingsChange[] }) {
  return (
    <Panel
      title="Change log"
      description="A settings edit has no commit and no diff behind it, so this is the only record of how the platform came to be configured the way it is."
    >
      {entries.length === 0 ? (
        <p className="text-small text-secondary">
          Nothing has been changed yet.
        </p>
      ) : (
        <ul className="flex flex-col divide-y divide-border">
          {entries.map((entry, index) => (
            <li
              key={`${entry.created_at}-${entry.field}-${index}`}
              className="flex flex-wrap items-baseline gap-x-2 gap-y-1 py-2.5 first:pt-0 last:pb-0 text-small"
            >
              <span className="font-bold text-ink">{labelFor(entry.field)}</span>
              <span className="text-muted line-through">{entry.old_value}</span>
              <span aria-hidden="true" className="text-muted">
                →
              </span>
              <span className="font-semibold text-ink">{entry.new_value}</span>
              <span className="ml-auto text-micro text-muted">
                {relativeTime(entry.created_at)} · key {entry.actor.slice(0, 6)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

const LABELS: Record<string, string> = Object.fromEntries(
  SECTIONS.flatMap((s) => s.fields.map((f) => [f.key, f.label])),
);

function labelFor(field: string): string {
  return LABELS[field] ?? field;
}

// --- Draft <-> settings ---------------------------------------------------

function toDraftValue(value: string | number | boolean | null): string | boolean | null {
  if (typeof value === "boolean") return value;
  if (value === null) return "";
  return String(value);
}

function toDraft(settings: TenantSettings): Draft {
  const draft = {} as Draft;
  for (const section of SECTIONS) {
    for (const field of section.fields) {
      draft[field.key] = toDraftValue(settings[field.key]);
    }
  }
  return draft;
}

function validate(field: Field, text: string): string | null {
  if (field.kind === "country") {
    if (text === "") return null;
    return /^[a-z]{2}$/.test(text)
      ? null
      : "Use a two-letter country code (e.g. gh), or leave it empty for worldwide.";
  }
  if (field.kind !== "number") return null;
  if (text.trim() === "") {
    return field.nullable ? null : "Enter a value.";
  }
  const parsed = Number(text);
  if (!Number.isFinite(parsed)) return "Enter a number.";
  if (field.min !== undefined && parsed < field.min) {
    return `Can't be below ${field.min}.`;
  }
  if (field.max !== undefined && parsed > field.max) {
    return `Can't be above ${field.max}.`;
  }
  return null;
}

/** What changed, what's unusable, and the patch body for the changed fields. */
function diff(saved: TenantSettings | null, draft: Draft | null) {
  const changed: SettingKey[] = [];
  const invalid: { key: SettingKey; message: string }[] = [];
  const patch: TenantSettingsUpdate = {};
  if (!saved || !draft) return { changed, invalid, patch };

  for (const section of SECTIONS) {
    for (const field of section.fields) {
      const value = draft[field.key];
      if (value === toDraftValue(saved[field.key])) continue;
      changed.push(field.key);

      if (typeof value === "boolean") {
        assign(patch, field.key, value);
        continue;
      }
      const text = value ?? "";
      const message = validate(field, text);
      if (message) {
        invalid.push({ key: field.key, message: `${field.label}: ${message}` });
        continue;
      }
      if (field.kind === "country") {
        assign(patch, field.key, text);
      } else if (text.trim() === "") {
        // Only reachable for a nullable field — an explicit null is how the
        // server is told to clear the search bias.
        assign(patch, field.key, null);
      } else {
        assign(patch, field.key, Number(text));
      }
    }
  }
  return { changed, invalid, patch };
}

function assign(
  patch: TenantSettingsUpdate,
  key: SettingKey,
  value: string | number | boolean | null,
) {
  // The key/value pairing is guaranteed by the field spec, but TypeScript can't
  // follow it across the union of value types.
  (patch as Record<string, unknown>)[key] = value;
}
