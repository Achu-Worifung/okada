import type { PlatformSettings } from "@/lib/admin-api";

/**
 * The settings form, described rather than hand-built.
 *
 * Twenty-odd inputs written out longhand is twenty-odd chances for one to drift
 * — a missing `onWheel` guard, a bound the server enforces and the form doesn't,
 * a label that stops matching what the field does. Declaring them once keeps the
 * form, its validation and its confirm-gating reading off the same source.
 *
 * Bounds here mirror `app/modules/platform/schemas.py`. They exist for the error
 * message, not the enforcement: the server rejects an out-of-range value whether
 * or not the browser did.
 */

export type SettingKey = keyof Omit<PlatformSettings, "verification_enforced">;

type Common = {
  key: SettingKey;
  label: string;
  hint?: string;
};

export type Field = Common &
  (
    | { kind: "toggle" }
    | {
        kind: "number";
        /** Shown inside the input, e.g. "GHS" or "km". */
        unit?: string;
        unitSide?: "left" | "right";
        step?: number;
        min?: number;
        max?: number;
        /** Whether the field may be left empty, meaning "unset". */
        nullable?: boolean;
      }
    | { kind: "country" }
  );

export type Section = {
  id: string;
  title: string;
  description: string;
  fields: Field[];
};

export const SECTIONS: Section[] = [
  {
    id: "launch",
    title: "Hourly pay",
    description:
      "A launch-period incentive: riders earn a flat hourly wage for the shifts they clock, on top of per-delivery pay. One switch for the whole platform.",
    fields: [
      {
        key: "hourly_pay_enabled",
        label: "Pay riders by the hour",
        hint: "Off means every rider earns per delivery only and can't clock a shift. Shifts already open finish and still pay.",
        kind: "toggle",
      },
      {
        key: "hourly_rate",
        label: "Hourly rate",
        hint: "Paid for every hour a rider is clocked on, whether or not they get a delivery.",
        kind: "number",
        unit: "GHS",
        step: 0.5,
        min: 0,
        max: 1_000,
      },
    ],
  },
  {
    id: "pricing",
    title: "Pricing",
    description:
      "The rate card every quote is built from, and how long a quoted price is held. A change applies to new quotes only — a delivery already booked keeps the fare it was quoted.",
    fields: [
      {
        key: "pricing_base_fare",
        label: "Base fare",
        hint: "Charged on every delivery before distance.",
        kind: "number",
        unit: "GHS",
        step: 0.5,
        min: 0,
        max: 10_000,
      },
      {
        key: "pricing_per_km",
        label: "Per kilometre",
        hint: "Multiplied by the road distance of the route.",
        kind: "number",
        unit: "GHS",
        step: 0.01,
        min: 0,
        max: 10_000,
      },
      {
        key: "pricing_service_fee",
        label: "Service fee",
        hint: "The platform's cut, added to every fare.",
        kind: "number",
        unit: "GHS",
        step: 0.5,
        min: 0,
        max: 10_000,
      },
      {
        key: "pricing_min_fare",
        label: "Minimum fare",
        hint: "No delivery is quoted below this, however short.",
        kind: "number",
        unit: "GHS",
        step: 0.5,
        min: 0,
        max: 10_000,
      },
      {
        key: "pricing_quote_ttl_seconds",
        label: "Quote hold time",
        hint: "How long a price shown to a customer is honoured at booking, even if the rate card changes in between. 0 turns it off — every booking is priced at the current rate.",
        kind: "number",
        unit: "sec",
        unitSide: "right",
        step: 30,
        min: 0,
        max: 86_400,
      },
    ],
  },
  {
    id: "maps",
    title: "Location search",
    description:
      "Where addresses can be searched, and how results are ranked. This is what a sender sees when they type into the pickup and drop-off fields.",
    fields: [
      {
        key: "maps_live",
        label: "Use a real geocoder",
        hint: "Off serves a small set of canned Accra places — for development only. Real search needs no account or API key.",
        kind: "toggle",
      },
      {
        key: "maps_country_code",
        label: "Restrict to a country",
        hint: "A two-letter code, e.g. gh. Leave empty to search worldwide — which is what lets the app be used outside the launch market.",
        kind: "country",
      },
      {
        key: "maps_bias_lat",
        label: "Search bias latitude",
        hint: "Optional. Results near this point rank higher; nothing is excluded. Accra is 5.6037.",
        kind: "number",
        step: 0.0001,
        min: -90,
        max: 90,
        nullable: true,
      },
      {
        key: "maps_bias_lng",
        label: "Search bias longitude",
        hint: "Set together with the latitude, or clear both. Accra is -0.1870.",
        kind: "number",
        step: 0.0001,
        min: -180,
        max: 180,
        nullable: true,
      },
    ],
  },
  {
    id: "dispatch",
    title: "Dispatch",
    description:
      "How an order finds a rider: how far out it looks, how long each rider gets to answer, and when it gives up.",
    fields: [
      {
        key: "dispatch_offer_timeout_s",
        label: "Offer timeout",
        hint: "How long one rider has to accept before the order moves on.",
        kind: "number",
        unit: "sec",
        unitSide: "right",
        step: 1,
        min: 5,
        max: 300,
      },
      {
        key: "dispatch_radius_km",
        label: "Starting search radius",
        hint: "How close a rider must be on the first attempt.",
        kind: "number",
        unit: "km",
        unitSide: "right",
        step: 0.5,
        min: 0.1,
        max: 500,
      },
      {
        key: "dispatch_radius_step_km",
        label: "Radius step",
        hint: "How much further each retry looks.",
        kind: "number",
        unit: "km",
        unitSide: "right",
        step: 0.5,
        min: 0.1,
        max: 500,
      },
      {
        key: "dispatch_radius_max_km",
        label: "Maximum search radius",
        hint: "The widest the search goes before giving up. Can't be below the starting radius.",
        kind: "number",
        unit: "km",
        unitSide: "right",
        step: 0.5,
        min: 0.1,
        max: 500,
      },
      {
        key: "dispatch_retry_backoff_s",
        label: "Retry wait",
        hint: "The pause before widening and trying again.",
        kind: "number",
        unit: "sec",
        unitSide: "right",
        step: 1,
        min: 0,
        max: 300,
      },
      {
        key: "dispatch_deadline_s",
        label: "Give-up deadline",
        hint: "An order still unmatched after this long is expired and the sender told. Must be at least one offer timeout.",
        kind: "number",
        unit: "sec",
        unitSide: "right",
        step: 10,
        min: 10,
        max: 3600,
      },
      {
        key: "dispatch_offer_grace_s",
        label: "Offer grace",
        hint: "Internal slack so the timeout job always sees the offer it's expiring. Leave alone unless offers are being missed.",
        kind: "number",
        unit: "sec",
        unitSide: "right",
        step: 1,
        min: 0,
        max: 300,
      },
      {
        key: "rider_presence_ttl_s",
        label: "Rider presence window",
        hint: "How long after a heartbeat a rider still counts as online. Shorter drops stale riders sooner and reaps live ones on a bad connection.",
        kind: "number",
        unit: "sec",
        unitSide: "right",
        step: 1,
        min: 5,
        max: 600,
      },
    ],
  },
  {
    id: "riders",
    title: "Riders & deliveries",
    description:
      "The limits riders and orders work inside — fatigue, route length, and how many riders a region will take.",
    fields: [
      {
        key: "max_shift_hours",
        label: "Shift cap",
        hint: "The most a rider may be clocked on in any rolling 24 hours. They can't clock in past it, and the app clocks them out at it. 0 disables the cap.",
        kind: "number",
        unit: "hrs",
        unitSide: "right",
        step: 0.5,
        min: 0,
        max: 24,
      },
      {
        key: "max_delivery_distance_km",
        label: "Longest delivery",
        hint: "A route beyond this is refused at booking — one rider carries a delivery end to end. 0 disables the cap.",
        kind: "number",
        unit: "km",
        unitSide: "right",
        step: 1,
        min: 0,
        max: 10_000,
      },
      {
        key: "default_region_rider_cap",
        label: "Default region rider cap",
        hint: "How many riders a region takes when it has no cap of its own.",
        kind: "number",
        step: 1,
        min: 0,
        max: 1_000_000,
      },
    ],
  },
  {
    id: "verification",
    title: "Verification",
    description:
      "Whether riders must have their documents approved before they can work.",
    fields: [
      {
        key: "require_rider_verification",
        label: "Require rider verification",
        hint: "Off treats every rider as approved — no documents, no review, no block on going online.",
        kind: "toggle",
      },
    ],
  },
  {
    id: "webhooks",
    title: "Partner webhooks",
    description:
      "Outbound delivery-status callbacks to API partners. The retry count is deployment config, not a setting — Celery binds it when the worker starts.",
    fields: [
      {
        key: "webhook_timeout_s",
        label: "Callback timeout",
        hint: "How long to wait on a partner's endpoint before treating the POST as failed.",
        kind: "number",
        unit: "sec",
        unitSide: "right",
        step: 1,
        min: 0.1,
        max: 120,
      },
    ],
  },
];

/**
 * Changes that need a confirm before they save.
 *
 * The bar is "moves money, or lowers a safety limit" — not "is a big number".
 * Gating every edit as heavily as the dangerous ones just teaches people to
 * click through both, so the ordinary tuning knobs save on one press.
 */
export function consequenceOf(
  key: SettingKey,
  before: PlatformSettings,
  pending: Record<SettingKey, string | boolean | null>,
): string | null {
  const after = pending[key];

  if (key === "hourly_pay_enabled") {
    return after === false
      ? "Every rider goes back to per-delivery pay and can't clock a shift. Shifts already open finish and still pay."
      : // The rate may be changing in the same save, so name the one about to
        // take effect rather than the one on record.
        `This starts paying every rider on the platform GHS ${Number(
          pending.hourly_rate,
        ).toFixed(2)} an hour. Wages accrue as soon as they clock a shift.`;
  }
  if (key === "require_rider_verification" && after === false) {
    return "Every rider — including ones who have never submitted a document — will be able to go online and take deliveries immediately.";
  }
  if (key === "max_shift_hours" && Number(after) === 0) {
    return "Riders will be able to stay clocked on with no limit. The fatigue cap is the only thing stopping an unbroken shift.";
  }
  if (key === "max_delivery_distance_km" && Number(after) === 0) {
    return "Deliveries of any length will be accepted, including inter-city routes no single rider should take.";
  }
  if (key === "maps_live" && after === false) {
    return "Address search will fall back to five canned Accra places. Senders outside that list will not be able to book.";
  }
  if (key === "pricing_quote_ttl_seconds" && Number(after) === 0) {
    return "Quoted prices will no longer be held. Every booking is priced at the current rate at checkout, so a customer can be charged more than they were just quoted if the rate card changes.";
  }
  // A rate that moves by a quarter is more likely a typo than a decision. The
  // quote-hold time is a duration, not a rate, so it's excluded here.
  if (
    (key.startsWith("pricing_") && key !== "pricing_quote_ttl_seconds") ||
    key === "hourly_rate"
  ) {
    const from = before[key] as number;
    const to = Number(after);
    if (from > 0 && Math.abs(to - from) / from >= BIG_RATE_CHANGE) {
      return key === "hourly_rate"
        ? `That's a jump from GHS ${from.toFixed(2)} to GHS ${to.toFixed(
            2,
          )} an hour — GHS ${(to * 8).toFixed(2)} per 8-hour shift, for every rider.`
        : `That's a jump from GHS ${from.toFixed(2)} to GHS ${to.toFixed(
            2,
          )} on every quote from now on.`;
    }
  }
  return null;
}

/** A rate change this large is a decimal-point slip until proven otherwise. */
const BIG_RATE_CHANGE = 0.25;
