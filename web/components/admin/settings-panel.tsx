"use client";

import { useCallback, useEffect, useState } from "react";
import { Button, Notice } from "@/components/developers/ui";
import {
  ConfirmAction,
  Panel,
  RefreshButton,
  Toggle,
  UpdatedStamp,
  money,
} from "@/components/admin/ui";
import { ApiError, adminApi, type PlatformSettings } from "@/lib/admin-api";

/** A rate change this large is a decimal-point slip until proven otherwise. */
const BIG_RATE_CHANGE = 0.25;

/**
 * Hourly pay: the platform-wide launch incentive.
 *
 * One global switch, not a per-rider flag. Every transition here moves real
 * money for every rider on the platform immediately, so all three — on, off,
 * and a large rate change — go through a two-step confirm that names the
 * consequence. The plain rate nudge (a cedi either way) does not; making the
 * safe edit as expensive as the dangerous one just teaches people to click
 * through both.
 */
export function SettingsPanel({
  adminKey,
  onAuthError,
  onSaved,
}: {
  adminKey: string;
  onAuthError: () => void;
  onSaved?: (settings: PlatformSettings) => void;
}) {
  const [saved, setSaved] = useState<PlatformSettings | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [rate, setRate] = useState("");
  const [readAt, setReadAt] = useState<Date | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [armed, setArmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const apply = useCallback((settings: PlatformSettings) => {
    setSaved(settings);
    setEnabled(settings.hourly_pay_enabled);
    setRate(String(settings.hourly_rate));
    setReadAt(new Date());
  }, []);

  const load = useCallback(
    async ({ keepEdits }: { keepEdits: boolean } = { keepEdits: false }) => {
      setBusy(true);
      try {
        const next = await adminApi.settings(adminKey);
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
    [adminKey, apply, onAuthError],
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

  const parsedRate = Number(rate);
  const rateValid = rate.trim() !== "" && Number.isFinite(parsedRate) && parsedRate >= 0;
  const togglingOn = saved !== null && enabled && !saved.hourly_pay_enabled;
  const togglingOff = saved !== null && !enabled && saved.hourly_pay_enabled;
  const rateChanged = saved !== null && rateValid && parsedRate !== saved.hourly_rate;
  const dirty = togglingOn || togglingOff || rateChanged;

  // A rate that moves by a quarter is more likely a typo than a decision.
  const bigRateJump =
    saved !== null &&
    rateChanged &&
    saved.hourly_rate > 0 &&
    Math.abs(parsedRate - saved.hourly_rate) / saved.hourly_rate >= BIG_RATE_CHANGE;

  const needsConfirm = togglingOn || togglingOff || bigRateJump;

  // Drop the armed confirm the moment the thing being confirmed changes.
  useEffect(() => {
    setArmed(false);
  }, [enabled, rate]);

  function reset() {
    if (saved) apply(saved);
    setError(null);
  }

  async function save() {
    if (!rateValid) return setError("Enter an hourly rate of 0 or more.");
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      const next = await adminApi.updateSettings(adminKey, {
        hourly_pay_enabled: enabled,
        hourly_rate: parsedRate,
      });
      apply(next);
      setArmed(false);
      onSaved?.(next);
      setDone(
        next.hourly_pay_enabled
          ? `Hourly pay is on at ${money(next.hourly_rate)} per hour.`
          : "Hourly pay is off — every rider is back on per-delivery pay.",
      );
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 403) return onAuthError();
      setError(
        caught instanceof ApiError ? caught.message : "Could not save the settings.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (loading) {
    return (
      <p className="py-12 text-center text-small text-muted" role="status">
        Loading the launch controls…
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      {error && <Notice tone="error">{error}</Notice>}
      {done && !dirty && <Notice tone="success">{done}</Notice>}

      <Panel
        title="Hourly pay"
        description="A launch-period incentive: riders earn a flat hourly wage for the shifts they clock, on top of per-delivery pay. One switch for the whole platform."
        action={
          <div className="flex items-center gap-3">
            <UpdatedStamp at={readAt} />
            <RefreshButton
              onRefresh={() => load({ keepEdits: dirty })}
              busy={busy}
              label="Re-read the launch settings"
            />
            {saved && (
              <span
                className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-micro font-bold ${
                  saved.hourly_pay_enabled
                    ? "bg-tint text-tint-ink"
                    : "bg-soft text-muted"
                }`}
              >
                <span
                  aria-hidden="true"
                  className={`h-1.5 w-1.5 rounded-full ${
                    saved.hourly_pay_enabled ? "bg-signal" : "bg-muted"
                  }`}
                />
                {saved.hourly_pay_enabled ? "On" : "Off"}
              </span>
            )}
          </div>
        }
      >
        <form
          className="flex flex-col gap-6"
          onSubmit={(event) => {
            event.preventDefault();
            if (!dirty || !rateValid) return;
            // Enter is a shortcut for reaching the button, not for skipping
            // the confirm it would arm.
            if (needsConfirm) setArmed(true);
            else save();
          }}
        >
          <Toggle
            checked={enabled}
            onChange={setEnabled}
            label="Pay riders by the hour"
            hint="Off means every rider earns per delivery only and can't clock a shift. Shifts already open finish and still pay."
          />

          <div>
            <label
              htmlFor="hourly-rate"
              className="block text-small font-bold tracking-[-0.01em] text-ink"
            >
              Hourly rate
            </label>
            <div className="relative mt-2">
              <span
                aria-hidden="true"
                className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-body font-bold text-muted"
              >
                GHS
              </span>
              <input
                id="hourly-rate"
                type="number"
                inputMode="decimal"
                min={0}
                step="0.5"
                value={rate}
                onChange={(e) => setRate(e.target.value)}
                // A stray scroll over a focused number input must not move
                // platform-wide pay.
                onWheel={(e) => e.currentTarget.blur()}
                aria-describedby="hourly-rate-hint"
                className="h-12 w-full rounded-field border border-border bg-surface pl-16 pr-4 text-body text-ink transition-colors duration-150 hover:border-slate focus:border-signal focus:outline-none focus-visible:border-signal focus-visible:outline-2 focus-visible:outline-signal focus-visible:outline-offset-2"
              />
            </div>
            <p id="hourly-rate-hint" className="mt-1.5 text-micro text-muted">
              {rateValid ? (
                <>
                  A rider on an 8-hour shift earns {money(parsedRate * 8)} in wages.
                  {rateChanged && saved && (
                    <> Currently {money(saved.hourly_rate)}/hour.</>
                  )}
                </>
              ) : (
                "Enter a rate of 0 or more."
              )}
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {needsConfirm ? (
              <ConfirmAction
                label="Save changes"
                tone={togglingOff ? "danger" : "primary"}
                confirmLabel={
                  togglingOff
                    ? "Yes, turn hourly pay off"
                    : togglingOn
                      ? `Yes, pay ${money(parsedRate)}/hour`
                      : `Yes, change to ${money(parsedRate)}/hour`
                }
                consequence={
                  togglingOff ? (
                    <>
                      Every rider goes back to per-delivery pay and can&rsquo;t clock a
                      shift. Shifts already open finish and still pay.
                    </>
                  ) : togglingOn ? (
                    <>
                      This starts paying every rider on the platform{" "}
                      {money(parsedRate)} an hour. Wages accrue as soon as they clock
                      a shift.
                    </>
                  ) : (
                    <>
                      That&rsquo;s a jump from {money(saved!.hourly_rate)} to{" "}
                      {money(parsedRate)} an hour —{" "}
                      {money(parsedRate * 8)} per 8-hour shift, for every rider.
                    </>
                  )
                }
                busy={busy}
                disabled={!dirty || !rateValid}
                armed={armed}
                onArmedChange={setArmed}
                onConfirm={save}
              />
            ) : (
              <Button type="submit" busy={busy} disabled={!dirty || !rateValid}>
                Save changes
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
        </form>
      </Panel>
    </div>
  );
}
