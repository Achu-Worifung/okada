"use client";

/**
 * Booking a job the fleet took by phone, WhatsApp, or over the counter.
 *
 * The fare is deliberately absent from this form. `DeliveryCreate` prices
 * server-side from the route and does not trust a client figure — so quoting
 * one here would either be a second pricing implementation to keep in step, or
 * a number that changes when the job is created, which is worse than no number.
 * The fare appears on the job the moment it exists.
 */

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Field, Notice, Select } from "@/components/ui";
import { Panel } from "@/components/console/ui";
import { AddressField } from "@/components/console/jobs/address-field";
import {
  ApiError,
  fleetApi,
  type BoardState,
  type ResolvedPlace,
} from "@/lib/fleet-api";
import { useLiveQuery, POLL_ELSEWHERE } from "@/lib/live/use-live-query";

const SIZES = [
  { value: "small", label: "Small — an envelope or a phone" },
  { value: "medium", label: "Medium — a shoebox" },
  { value: "large", label: "Large — a full backpack" },
] as const;

const VERIFICATION = [
  { value: "none", label: "None — hand it over" },
  { value: "otp", label: "Code — the recipient reads out a number" },
  { value: "signature", label: "Signature" },
  { value: "photo", label: "Photo of the handover" },
] as const;

export function CreateJob() {
  const router = useRouter();
  const [pickup, setPickup] = useState<ResolvedPlace | null>(null);
  const [dropoff, setDropoff] = useState<ResolvedPlace | null>(null);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [size, setSize] = useState<string>("small");
  const [verification, setVerification] = useState<string>("none");
  const [description, setDescription] = useState("");
  const [rider, setRider] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Set only when a rider was requested and the job booked anyway, unassigned
  // — a stale picker, not a failure. Holds the console here instead of
  // auto-navigating, so the reason is the last thing the dispatcher sees
  // before deciding what to do about it.
  const [booked, setBooked] = useState<{ jobId: string; reason: string } | null>(
    null,
  );

  // Only riders free to take it right now — same source and the same filter
  // the job detail page's own assign picker uses. This is a courtesy, not a
  // guarantee: the backend re-checks at the moment of booking, because a
  // rider can stop being free in the time it takes to fill out this form.
  const board = useLiveQuery<BoardState>({
    fetcher: fleetApi.board,
    intervals: { foreground: POLL_ELSEWHERE },
  });
  const free = (board.data?.riders ?? []).filter((r) => !r.delivery_id);

  const ready =
    pickup !== null && dropoff !== null && name.trim() !== "" && phone.trim() !== "";

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    setBooked(null);
    try {
      const result = await fleetApi.createJob({
        pickup_address: pickup.address,
        pickup_lat: pickup.lat,
        pickup_lng: pickup.lng,
        dropoff_address: dropoff.address,
        dropoff_lat: dropoff.lat,
        dropoff_lng: dropoff.lng,
        recipient_name: name.trim(),
        recipient_phone: phone.trim(),
        package_size: size,
        package_description: description.trim() || null,
        verification_method: verification,
        // The fleet collects from its own customer however it already does.
        // Nothing about this booking puts money through us.
        payment_method: "cash",
        rider_id: rider || undefined,
      });
      if (rider && result.rider_unavailable_reason) {
        setBooked({
          jobId: result.delivery.id,
          reason: result.rider_unavailable_reason,
        });
        setBusy(false);
        return;
      }
      router.replace(`/console/jobs/${result.delivery.id}`);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Couldn't book that job.",
      );
      setBusy(false);
    }
  }

  if (booked) {
    return (
      <Notice tone="info" icon="alert">
        <p>
          The job is booked, but not with the rider you picked —{" "}
          {booked.reason.charAt(0).toLowerCase() + booked.reason.slice(1)} It went
          out unassigned instead.
        </p>
        <p className="mt-3">
          <Link
            href={`/console/jobs/${booked.jobId}`}
            className="font-bold text-signal underline underline-offset-2"
          >
            Open the job to assign someone else
          </Link>
        </p>
      </Notice>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-6">
      {error && <Notice tone="error">{error}</Notice>}

      <Panel
        title="Where"
        description="Type the address and pick it from the list — that is what pins it on the map."
      >
        <div className="grid gap-5 sm:grid-cols-2">
          <AddressField label="Pick up from" value={pickup} onResolved={setPickup} />
          <AddressField label="Deliver to" value={dropoff} onResolved={setDropoff} />
        </div>
      </Panel>

      <Panel
        title="Who"
        description="The person waiting for it. They get the tracking link."
      >
        <div className="grid gap-5 sm:grid-cols-2">
          <Field
            label="Recipient name"
            value={name}
            onChange={setName}
            maxLength={120}
            required
          />
          <Field
            label="Recipient phone"
            type="text"
            inputMode="tel"
            value={phone}
            onChange={setPhone}
            maxLength={20}
            required
          />
        </div>
      </Panel>

      <Panel title="What">
        <div className="grid gap-5 sm:grid-cols-2">
          <Select
            label="Package size"
            value={size}
            onChange={setSize}
            options={[...SIZES]}
          />
          <Select
            label="Handover"
            value={verification}
            onChange={setVerification}
            options={[...VERIFICATION]}
          />
          <div className="sm:col-span-2">
            <Field
              label="Anything the rider should know"
              hint="Optional. Gate code, floor, who to ask for."
              value={description}
              onChange={setDescription}
              maxLength={255}
            />
          </div>
        </div>
      </Panel>

      <Panel
        title="Rider"
        description="Optional. Leave it on the pool and assign someone from the board once it's booked, or hand it straight to a rider who's free right now."
      >
        <Select
          label="Give it to"
          value={rider}
          onChange={setRider}
          options={[
            { value: "", label: "Leave it in the pool" },
            ...free.map((r) => ({
              value: r.user_id,
              label: `${r.name ?? "Unnamed rider"}${r.vehicle ? ` · ${r.vehicle}` : ""}`,
            })),
          ]}
          hint={
            free.length === 0
              ? "Nobody is free right now — the job still books, just unassigned."
              : undefined
          }
        />
      </Panel>

      <div className="flex items-center gap-3">
        <Button type="submit" disabled={!ready} busy={busy}>
          Book it
        </Button>
        {!ready && (
          <p className="text-micro text-muted">
            Both addresses have to be picked from the list, and the recipient
            needs a name and a number.
          </p>
        )}
      </div>
    </form>
  );
}
