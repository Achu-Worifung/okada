"use client";

/**
 * Which fleet our operations console is looking at, and the banner saying so.
 *
 * Slice 3 bound the `X-Admin-Key` surface to the founding tenant — right for a
 * single-fleet deployment, useless the moment there are two, because every
 * support question would be answered about the wrong company. Slice 5 built
 * the crossing: `impersonation_sessions`, time-boxed, reasoned, and visible to
 * the fleet on their own Team page. This is the front of it.
 *
 * Three properties the markup is shaped around:
 *
 * **The reason is required and free text.** "Why were you in this fleet's data
 * on the 4th?" should have an answer written before the question was asked,
 * and a dropdown of canned reasons is a slower way of writing nothing.
 *
 * **The banner is loud and always present.** Reading somebody else's business
 * must never be a quiet state. If it were possible to forget which fleet is on
 * screen, the honest thing would be to make it impossible to forget.
 *
 * **Ending it is one click, next to the banner.** A support tool you have to
 * hunt through a menu to leave is one people stay inside.
 */

import { useCallback, useEffect, useState } from "react";
import { Button, Field, Notice, Select } from "@/components/ui";
import { Icon } from "@/components/icons";
import {
  ApiError,
  adminApi,
  setImpersonatedTenant,
  type TenantSummary,
} from "@/lib/admin-api";

const MIN_REASON = 10; // matches ImpersonationStart on the backend

export function TenantSwitcher({
  adminKey,
  onSwitched,
}: {
  adminKey: string;
  /** Called with the fleet's name whenever the impersonation state is (re)read
   *  — on mount, and after starting or stopping a switch — so the console can
   *  gate its fleet-scoped tabs on it, not just this banner. Null means nobody
   *  is inside a fleet right now. */
  onSwitched: (tenantName: string | null) => void;
}) {
  const [tenants, setTenants] = useState<TenantSummary[]>([]);
  const [choice, setChoice] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const rows = await adminApi.tenants(adminKey);
      setTenants(rows);
      // The server is the authority on which fleet we are inside — not what
      // this browser thinks it clicked, and not a value left in memory from
      // before a reload.
      const inside = rows.find((row) => row.impersonating);
      setImpersonatedTenant(inside?.id ?? null);
      onSwitched(inside?.name ?? null);
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Couldn't list fleets.",
      );
    }
  }, [adminKey, onSwitched]);

  useEffect(() => {
    void load();
  }, [load]);

  const current = tenants.find((row) => row.impersonating) ?? null;

  async function start() {
    setBusy(true);
    setError(null);
    try {
      await adminApi.impersonate(adminKey, choice, reason.trim());
      setImpersonatedTenant(choice);
      setReason("");
      await load(); // re-reads the roster, and reports the new fleet via onSwitched
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Couldn't switch.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function stop() {
    setBusy(true);
    setError(null);
    try {
      await adminApi.endImpersonation(adminKey);
      setImpersonatedTenant(null);
      await load(); // re-reads the roster, and reports the switch is over via onSwitched
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Couldn't stop.",
      );
    } finally {
      setBusy(false);
    }
  }

  if (current) {
    return (
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-card border border-[#c8871b] bg-[#fbf1de] px-4 py-3">
        <p className="flex items-center gap-2 text-small text-[#8a5e13]">
          <Icon name="alert" size={17} strokeWidth={2.2} className="flex-none" />
          <span>
            You are reading <strong>{current.name}</strong>&rsquo;s data. Every
            screen below is theirs, and they can see that you looked.
          </span>
        </p>
        <Button variant="secondary" busy={busy} onClick={stop}>
          Stop looking
        </Button>
      </div>
    );
  }

  return (
    <div className="mb-6 rounded-card border border-border bg-surface p-4">
      {error && (
        <div className="mb-3">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      <p className="text-small font-bold text-ink">Look at a fleet&rsquo;s data</p>
      <p className="measure mt-1 text-micro text-secondary">
        Time-boxed to 30 minutes, written down, and shown to the fleet on their
        own Team page. Without this, Overview, Jobs, Riders, Disputes, Regions,
        Broadcasts and Settings stay hidden — each one belongs to a fleet, and
        none of them will guess which.
      </p>
      <div className="mt-4 flex flex-wrap items-end gap-3">
        <div className="min-w-[14rem]">
          <Select
            label="Fleet"
            value={choice}
            onChange={setChoice}
            options={[
              { value: "", label: "Pick a fleet…" },
              ...tenants.map((row) => ({
                value: row.id,
                label: `${row.name} (${row.slug})`,
              })),
            ]}
          />
        </div>
        <div className="min-w-[20rem] flex-1">
          <Field
            label="Why"
            hint="A ticket number and what you are checking. At least ten characters."
            value={reason}
            onChange={setReason}
            maxLength={500}
          />
        </div>
        <Button
          disabled={!choice || reason.trim().length < MIN_REASON}
          busy={busy}
          onClick={start}
        >
          Start looking
        </Button>
      </div>
    </div>
  );
}
