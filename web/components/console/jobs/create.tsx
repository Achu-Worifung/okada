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

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Field, Notice, Select } from "@/components/ui";
import { Panel } from "@/components/console/ui";
import { AddressField } from "@/components/console/jobs/address-field";
import { ApiError, fleetApi, type ResolvedPlace } from "@/lib/fleet-api";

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
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const ready =
    pickup !== null && dropoff !== null && name.trim() !== "" && phone.trim() !== "";

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!ready) return;
    setBusy(true);
    setError(null);
    try {
      const job = await fleetApi.createJob({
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
      });
      router.replace(`/console/jobs/${job.id}`);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : "Couldn't book that job.",
      );
      setBusy(false);
    }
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
