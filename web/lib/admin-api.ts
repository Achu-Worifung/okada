/**
 * Browser client for the OkadaDrop admin console.
 *
 * The admin surface is authenticated by the shared `X-Admin-Key` secret (the
 * same one the backend's verification/partner-key admin uses), not a JWT — so
 * this is a thin sibling of `lib/api.ts` that swaps the header. The key lives in
 * this browser's localStorage and is only ever sent straight to the OkadaDrop API;
 * the Next server never sees it, so `/admin` stays static like the rest of the
 * site.
 */

import { ApiError, API_BASE_URL } from "@/lib/api";

export { ApiError, API_BASE_URL };

/* -------------------------------------------------------- impersonation --- */

/**
 * Which fleet this console is currently reading.
 *
 * Held here, and attached by `adminRequest` to **every** call, rather than
 * threaded through each screen. That is deliberate: a screen that forgot the
 * header would quietly answer about the founding tenant while the banner above
 * it named somebody else — support looking at the wrong company's data and
 * having no way to tell. One place to set it is one place to get it wrong.
 *
 * The header is only a name. `impersonation_sessions` decides whether this key
 * may currently read that fleet, so a stale value here reads nothing it should
 * not; it would simply answer about the founding tenant, which is what the
 * banner then has to be honest about.
 */
let impersonated: string | null = null;

export function setImpersonatedTenant(tenantId: string | null): void {
  impersonated = tenantId;
}

export function impersonatedTenant(): string | null {
  return impersonated;
}

const KEY_STORE = "soma.admin.key";

export function readAdminKey(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(KEY_STORE);
  } catch {
    return null;
  }
}

export function writeAdminKey(key: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (key === null) window.localStorage.removeItem(KEY_STORE);
    else window.localStorage.setItem(KEY_STORE, key);
  } catch {
    /* storage can be blocked; the console still works, it just won't persist */
  }
}

type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  params?: Record<string, string | number | boolean | undefined | null>;
};

function withQuery(path: string, params?: RequestOptions["params"]): string {
  if (!params) return path;
  const search = new URLSearchParams();
  for (const [name, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") {
      search.set(name, String(value));
    }
  }
  const query = search.toString();
  return query ? `${path}?${query}` : path;
}

/** One admin request, unwrapping the backend's `{error:{code,message}}` envelope. */
export async function adminRequest<T>(
  key: string,
  path: string,
  { method = "GET", body, params }: RequestOptions = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${withQuery(path, params)}`, {
      method,
      headers: {
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
        "X-Admin-Key": key,
        // Attached to everything, never per call — see the note above.
        ...(impersonated ? { "X-Tenant": impersonated } : {}),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(
      `Could not reach the API at ${API_BASE_URL}. Check that the backend is running.`,
      0,
      "network_error",
    );
  }

  if (response.status === 204) return undefined as T;

  const payload = await response.json().catch(() => null);

  if (!response.ok) {
    const envelope = (
      payload as {
        error?: {
          code?: string;
          message?: string;
          details?: Record<string, unknown>;
        };
      } | null
    )?.error;
    const specific =
      envelope?.code === "validation_error"
        ? firstValidationMessage(envelope.details)
        : null;
    throw new ApiError(
      specific ?? envelope?.message ?? `Request failed (${response.status}).`,
      response.status,
      envelope?.code ?? "http_error",
      envelope?.details ?? {},
    );
  }

  return payload as T;
}

/**
 * Pydantic's first field error as a sentence an operator can act on.
 *
 * The backend wraps validation failures in the same `{error:{code,message}}`
 * envelope as everything else, so `message` is only ever the generic "Request
 * validation failed." — useless when the real problem is one named field (a
 * reserved subdomain, a mistyped date). This digs the field and reason back out
 * of `details.errors` so the form can say *which* field and *why*.
 */
function firstValidationMessage(details: unknown): string | null {
  const errors = (details as { errors?: unknown } | null)?.errors;
  if (!Array.isArray(errors) || errors.length === 0) return null;
  const first = errors[0] as {
    loc?: unknown[];
    msg?: string;
    ctx?: { error?: string };
  };
  // A validator that raised `ValueError` puts the clean text in `ctx.error`;
  // `msg` for those carries a "Value error, " prefix, so prefer `ctx.error`.
  const reason = first.ctx?.error ?? first.msg;
  if (!reason) return null;
  const field = Array.isArray(first.loc) ? first.loc[first.loc.length - 1] : null;
  return typeof field === "string" && field !== "body"
    ? `${field}: ${reason}`
    : reason;
}

/* ---------------------------------------------------------------- types ---
   Mirrors of app/modules/admin/schemas.py — only the fields the console reads.
   -------------------------------------------------------------------------- */

export type DeliveryStatus =
  | "pending"
  | "accepted"
  | "picked_up"
  | "in_transit"
  | "delivered"
  | "cancelled"
  | "expired";

export type VerificationStatus =
  | "incomplete"
  | "pending"
  | "action_needed"
  | "approved";

export type DocumentStatus = "pending" | "approved" | "rejected";

export type AdminOverview = {
  total_deliveries: number;
  pending_deliveries: number;
  active_deliveries: number;
  delivered_deliveries: number;
  cancelled_deliveries: number;
  expired_deliveries: number;
  deliveries_today: number;
  status_breakdown: Record<string, number>;
  revenue_total: number;
  revenue_today: number;
  average_fare: number;
  total_users: number;
  total_senders: number;
  total_riders: number;
  online_riders: number;
  /** Accounts created since midnight UTC, both roles. */
  new_users_today: number;
  /** Accounts currently suspended, both roles. */
  banned_users: number;
  pending_verifications: number;
  action_needed_drivers: number;
  /** Rider disputes still awaiting operator action. */
  open_disputes: number;
};

export type AdminDelivery = {
  id: string;
  status: DeliveryStatus;
  order_group_id: string | null;
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  dropoff_address: string;
  dropoff_lat: number;
  dropoff_lng: number;
  stop_count: number;
  package_size: string;
  recipient_name: string;
  recipient_phone: string;
  scheduled_at: string | null;
  total_fare: number;
  payment_method: string;
  payment_status: string;
  rating: number | null;
  sender_id: string;
  sender_name: string | null;
  sender_phone: string | null;
  rider_id: string | null;
  rider_name: string | null;
  rider_phone: string | null;
  created_at: string;
};

export type AdminDeliveryEvent = {
  status: DeliveryStatus;
  lat: number | null;
  lng: number | null;
  note: string | null;
  created_at: string;
};

export type AdminDeliveryDetail = AdminDelivery & {
  base_fare: number;
  distance_km: number;
  distance_fee: number;
  service_fee: number;
  package_description: string | null;
  events: AdminDeliveryEvent[];
};

export type AdminDeliveryPage = {
  total: number;
  items: AdminDelivery[];
};

export type AdminDriverDocument = {
  id: string;
  type: string;
  status: DocumentStatus;
  note: string | null;
  /** When the document expires (licence/insurance/ID), ISO 8601, or null. */
  expires_at: string | null;
  created_at: string;
  updated_at: string;
};

export type AdminDriver = {
  user_id: string;
  name: string | null;
  phone: string;
  avatar_initial: string | null;
  joined_at: string;
  is_online: boolean;
  vehicle: string | null;
  verification_status: VerificationStatus;
  /** Moderation: a banned rider can't go online or take jobs. */
  is_banned: boolean;
  ban_reason: string | null;
  banned_at: string | null;
  /** Swept into the waitlist for dormancy — not a ban; their region spot was freed. */
  waitlisted: boolean;
  waitlisted_at: string | null;
  region_id: string | null;
  completed_deliveries: number;
  total_earned: number;
  /** Wages from completed shifts, while the launch hourly-pay incentive is on. */
  hourly_earned: number;
  documents: AdminDriverDocument[];
};

export type AdminDriverPage = {
  total: number;
  items: AdminDriver[];
};

/** A customer row in the user roster (`GET /admin/users`). */
export type AdminUser = {
  user_id: string;
  name: string | null;
  phone: string;
  avatar_initial: string | null;
  joined_at: string;
  /** Moderation: a banned user can't sign in or place an order. */
  is_banned: boolean;
  ban_reason: string | null;
  banned_at: string | null;
  /** The terms version they last accepted; null means they never have. */
  terms_accepted_version: string | null;
  total_orders: number;
  completed_orders: number;
  cancelled_orders: number;
  active_orders: number;
  total_spend: number;
  /** Share of *finished* orders that ended cancelled, 0–1. */
  cancellation_rate: number;
  last_order_at: string | null;
  disputes_filed: number;
};

export type AdminUserPage = {
  total: number;
  items: AdminUser[];
};

export type AdminUserOrder = {
  id: string;
  status: DeliveryStatus;
  pickup_address: string;
  dropoff_address: string;
  total_fare: number;
  payment_method: string;
  payment_status: string;
  rider_name: string | null;
  rating: number | null;
  created_at: string;
};

/** A saved MoMo account. The phone arrives masked; the recipient code never does. */
export type AdminUserPaymentMethod = {
  id: string;
  provider: string;
  account_name: string;
  masked_phone: string;
  is_default: boolean;
  created_at: string;
};

/** A registered push device. `token_hint` is a fingerprint, not a usable token. */
export type AdminUserDevice = {
  platform: string;
  token_hint: string;
  created_at: string;
};

export type AdminUserDetail = AdminUser & {
  recent_orders: AdminUserOrder[];
  payment_methods: AdminUserPaymentMethod[];
  devices: AdminUserDevice[];
};

/** One entry in an account's moderation history (`GET /admin/{drivers,users}/{id}/moderation`). */
export type AdminModerationEvent = {
  id: string;
  /** "ban" | "unban". */
  action: string;
  reason: string | null;
  /** A fingerprint of the admin key that acted, not a person. */
  actor: string;
  created_at: string;
};

/**
 * Every operator-tunable knob (`app/modules/platform/schemas.py`).
 *
 * These are stored server-side, not environment variables: the env seeds each
 * one the first time the settings row is read and is ignored afterwards, so
 * this console is where they actually live. A change is live platform-wide on
 * the next request, with no redeploy.
 */
export type TenantSettings = {
  // Launch incentive
  hourly_pay_enabled: boolean;
  hourly_rate: number;

  // Maps / location search
  maps_live: boolean;
  /** ISO 3166-1 alpha-2, or "" for worldwide search. */
  maps_country_code: string;
  maps_bias_lat: number | null;
  maps_bias_lng: number | null;

  // Pricing
  pricing_base_fare: number;
  pricing_per_km: number;
  pricing_service_fee: number;
  pricing_min_fare: number;
  /** How long a quoted price is held at booking. 0 turns quote locking off. */
  pricing_quote_ttl_seconds: number;

  // Delivery constraints
  max_delivery_distance_km: number;

  // Riders
  max_shift_hours: number;
  default_region_rider_cap: number;

  // Dispatch
  dispatch_offer_timeout_s: number;
  dispatch_offer_grace_s: number;
  dispatch_radius_km: number;
  dispatch_radius_max_km: number;
  dispatch_radius_step_km: number;
  dispatch_retry_backoff_s: number;
  dispatch_deadline_s: number;
  rider_presence_ttl_s: number;

  // Verification
  require_rider_verification: boolean;

  // Webhooks
  webhook_timeout_s: number;

  /**
   * Read-only: production enforces rider verification whatever the toggle
   * says, so the console can show the switch as overridden rather than letting
   * an operator believe they turned it off.
   */
  verification_enforced: boolean;
};

/** Any subset of the settings — omitted fields are left alone. */
export type TenantSettingsUpdate = Partial<
  Omit<TenantSettings, "verification_enforced">
>;

/** One field an operator changed (`GET /admin/settings/history`). */
export type TenantSettingsChange = {
  field: string;
  old_value: string;
  new_value: string;
  /** A fingerprint of the admin key used, not a person. */
  actor: string;
  created_at: string;
};

/** A service area, with its rider cap and how full it is. */
export type AdminRegion = {
  id: string;
  name: string;
  slug: string;
  is_active: boolean;
  rider_cap: number;
  rider_count: number;
  accepting_riders: boolean;
  /** null when the region falls back to the platform default cap. */
  rider_cap_override: number | null;
  created_at: string;
};

export type AnnouncementTarget = "all" | "senders" | "riders" | "region";

/** One past broadcast, from the log. */
export type Announcement = {
  id: string;
  title: string;
  body: string;
  target: AnnouncementTarget;
  region_id: string | null;
  recipient_count: number;
  created_at: string;
};

/** A send result — `replayed` means the server recognised the idempotency key
 *  and returned the original send rather than pushing again. */
export type AnnouncementResult = Announcement & { replayed: boolean };

/* ----------------------------------------------------------- disputes --- */

export type DisputeReason =
  | "damaged"
  | "lost"
  | "not_delivered"
  | "late"
  | "rude_behaviour"
  | "unsafe_riding"
  | "overcharged"
  | "other";

export type DisputeStatus = "open" | "under_review" | "resolved" | "dismissed";

/**
 * Where the disputed fare goes once the case closes. Separate from the status
 * because "resolved" covers banning a rider and refunding a sender alike, and
 * the rider's held fare cannot be released on a guess.
 */
export type DisputeOutcome = "release_to_rider" | "refund_sender";

/** One rider dispute with both parties and its order context, for the console. */
export type AdminDispute = {
  id: string;
  delivery_id: string;
  rider_id: string;
  reason: DisputeReason;
  description: string;
  status: DisputeStatus;
  outcome: DisputeOutcome | null;
  resolution_note: string | null;
  created_at: string;
  resolved_at: string | null;
  sender_id: string;
  sender_name: string | null;
  sender_phone: string | null;
  rider_name: string | null;
  rider_phone: string | null;
  rider_banned: boolean;
  pickup_address: string;
  dropoff_address: string;
  delivery_status: string;
  total_fare: number;
};

export type AdminDisputePage = {
  total: number;
  /** How many are still awaiting action across the platform (badge count). */
  open_total: number;
  items: AdminDispute[];
};

/**
 * Fetch a driver document's file as an object URL for an `<img>`/`<iframe>`.
 *
 * The file endpoint is header-authenticated (`X-Admin-Key`), which a bare
 * `<img src>` can't send — so we fetch the bytes with the header and hand back a
 * blob URL. Revoke it with {@link URL.revokeObjectURL} when the viewer closes.
 */
export async function fetchDocumentObjectUrl(
  key: string,
  documentId: string,
): Promise<string> {
  const response = await fetch(
    `${API_BASE_URL}/admin/drivers/documents/${documentId}/file`,
    { headers: { "X-Admin-Key": key } },
  );
  if (!response.ok) {
    throw new ApiError(
      `Could not load the document (${response.status}).`,
      response.status,
      "document_error",
    );
  }
  return URL.createObjectURL(await response.blob());
}

export type TenantSummary = {
  id: string;
  slug: string;
  name: string;
  status: string;
  billing_mode: "direct" | "reseller";
  created_at: string;
  /** Whether this key is currently switched into that fleet. */
  impersonating: boolean;
};

export type PlanTier = "starter" | "growth" | "pro" | "pro_max";

/** What POST /admin/tenants takes to stand a fleet up. */
export type TenantProvisionRequest = {
  name: string;
  slug: string;
  owner_email: string;
  plan_tier: PlanTier;
  legal_name?: string | null;
  support_phone?: string | null;
  courier_licence_ref?: string | null;
  licence_expires_at?: string | null;
  insurance_ref?: string | null;
};

/**
 * The one-time result of provisioning. `temporary_password` is returned here
 * and nowhere else — it is not stored readably and no endpoint replays it, so
 * it has to be captured from this response and handed to the owner.
 */
export type ProvisionedTenant = {
  tenant_id: string;
  slug: string;
  name: string;
  status: string;
  plan_tier: PlanTier;
  owner_email: string;
  temporary_password: string;
  console_url_hint: string;
};

export const adminApi = {
  /** Every fleet, for the switcher. The one cross-tenant read with no
   *  impersonation session behind it — you cannot ask somebody to switch
   *  before showing them what there is to switch into. */
  tenants: (key: string, q?: string) =>
    adminRequest<TenantSummary[]>(key, "/admin/tenants", {
      params: q ? { q } : undefined,
    }),

  /** Stand a new fleet up: the tenant, its service account and its owner.
   *  Returns the owner's one-time temporary password. */
  createTenant: (key: string, body: TenantProvisionRequest) =>
    adminRequest<ProvisionedTenant>(key, "/admin/tenants", {
      method: "POST",
      body,
    }),

  impersonate: (key: string, tenantId: string, reason: string) =>
    adminRequest<{ id: string; expires_at: string }>(
      key,
      `/admin/tenants/${tenantId}/impersonate`,
      { method: "POST", body: { reason } },
    ),

  endImpersonation: (key: string) =>
    adminRequest<void>(key, "/admin/impersonate", { method: "DELETE" }),

  /** The manual half of how we get paid (§3.3). A transfer landed; record it. */
  recordPayment: (
    key: string,
    invoiceId: string,
    body: {
      amount_minor: number;
      rail?: string;
      reference?: string | null;
      wht_amount_minor?: number;
      wht_certificate_ref?: string | null;
    },
  ) =>
    adminRequest<{ id: string; status: string; settled_minor: number }>(
      key,
      `/admin/billing/invoices/${invoiceId}/payments`,
      { method: "POST", body },
    ),

  overview: (key: string) => adminRequest<AdminOverview>(key, "/admin/overview"),

  deliveries: (
    key: string,
    params: { status?: string; q?: string; limit?: number; offset?: number },
  ) => adminRequest<AdminDeliveryPage>(key, "/admin/deliveries", { params }),

  delivery: (key: string, id: string) =>
    adminRequest<AdminDeliveryDetail>(key, `/admin/deliveries/${id}`),

  drivers: (key: string, params: { q?: string; limit?: number; offset?: number }) =>
    adminRequest<AdminDriverPage>(key, "/admin/drivers", { params }),

  driver: (key: string, userId: string) =>
    adminRequest<AdminDriver>(key, `/admin/drivers/${userId}`),

  /** Ban a rider from working — knocks them offline and blocks new jobs. */
  banDriver: (key: string, userId: string, reason?: string | null) =>
    adminRequest<AdminDriver>(key, `/admin/drivers/${userId}/ban`, {
      method: "POST",
      body: { reason: reason ?? null },
    }),

  /** Lift a rider's ban. */
  unbanDriver: (key: string, userId: string) =>
    adminRequest<AdminDriver>(key, `/admin/drivers/${userId}/unban`, {
      method: "POST",
      body: {},
    }),

  /** A driver's ban/unban history, newest first. */
  driverModeration: (key: string, userId: string) =>
    adminRequest<AdminModerationEvent[]>(
      key,
      `/admin/drivers/${userId}/moderation`,
    ),

  /** The customer roster. `banned` filters server-side, so the pager stays true. */
  users: (
    key: string,
    params: { q?: string; banned?: boolean; limit?: number; offset?: number },
  ) => adminRequest<AdminUserPage>(key, "/admin/users", { params }),

  user: (key: string, userId: string) =>
    adminRequest<AdminUserDetail>(key, `/admin/users/${userId}`),

  /** Suspend a customer — blocks sign-in and new orders. */
  banUser: (key: string, userId: string, reason?: string | null) =>
    adminRequest<AdminUserDetail>(key, `/admin/users/${userId}/ban`, {
      method: "POST",
      body: { reason: reason ?? null },
    }),

  /** Lift a customer's suspension. */
  unbanUser: (key: string, userId: string) =>
    adminRequest<AdminUserDetail>(key, `/admin/users/${userId}/unban`, {
      method: "POST",
      body: {},
    }),

  /** A customer's suspension history, newest first. */
  userModeration: (key: string, userId: string) =>
    adminRequest<AdminModerationEvent[]>(key, `/admin/users/${userId}/moderation`),

  /** Rider disputes, newest first, optionally filtered by review status. */
  disputes: (
    key: string,
    params: { status?: string; limit?: number; offset?: number },
  ) => adminRequest<AdminDisputePage>(key, "/admin/disputes", { params }),

  dispute: (key: string, id: string) =>
    adminRequest<AdminDispute>(key, `/admin/disputes/${id}`),

  /** Advance/close a dispute, optionally banning the rider in the same step. */
  resolveDispute: (
    key: string,
    id: string,
    body: {
      status: DisputeStatus;
      /** Required when closing as `resolved`; the API rejects it otherwise. */
      outcome?: DisputeOutcome | null;
      note?: string | null;
      ban_rider?: boolean;
      ban_reason?: string | null;
    },
  ) =>
    adminRequest<AdminDispute>(key, `/admin/disputes/${id}/resolve`, {
      method: "POST",
      body,
    }),

  reviewDocument: (
    key: string,
    documentId: string,
    body: { status: DocumentStatus; note?: string | null; expires_at?: string | null },
  ) =>
    adminRequest<AdminDriverDocument>(
      key,
      `/admin/drivers/documents/${documentId}/review`,
      { method: "POST", body },
    ),

  settings: (key: string) => adminRequest<TenantSettings>(key, "/admin/settings"),

  updateSettings: (key: string, body: TenantSettingsUpdate) =>
    adminRequest<TenantSettings>(key, "/admin/settings", {
      method: "PATCH",
      body,
    }),

  settingsHistory: (key: string) =>
    adminRequest<TenantSettingsChange[]>(key, "/admin/settings/history"),

  regions: (key: string) => adminRequest<AdminRegion[]>(key, "/admin/regions"),

  createRegion: (
    key: string,
    body: { name: string; slug: string; rider_cap?: number | null; is_active: boolean },
  ) => adminRequest<AdminRegion>(key, "/admin/regions", { method: "POST", body }),

  updateRegion: (
    key: string,
    regionId: string,
    body: { name?: string; rider_cap?: number | null; is_active?: boolean },
  ) =>
    adminRequest<AdminRegion>(key, `/admin/regions/${regionId}`, {
      method: "PATCH",
      body,
    }),

  /** The broadcast log, newest first. */
  announcements: (key: string, limit = 20) =>
    adminRequest<Announcement[]>(key, "/admin/notifications", {
      params: { limit },
    }),

  /** How many people a target would reach — asked before sending, never after. */
  audienceSize: (
    key: string,
    params: { target: AnnouncementTarget; region_id?: string | null },
  ) =>
    adminRequest<{ recipients: number }>(key, "/admin/notifications/audience", {
      params: { target: params.target, region_id: params.region_id ?? undefined },
    }),

  broadcast: (
    key: string,
    body: {
      title: string;
      body: string;
      target: AnnouncementTarget;
      region_id?: string | null;
      /** Minted per composed message; replaying it can't double-send. */
      idempotency_key: string;
    },
  ) =>
    adminRequest<AnnouncementResult>(key, "/admin/notifications", {
      method: "POST",
      body,
    }),
};
