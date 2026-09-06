/**
 * The console's client for the fleet API.
 *
 * Calls the Next server's proxy at `/api/fleet/*`, never the backend directly.
 * There is no token here and no way to obtain one: the session lives in an
 * httpOnly cookie the browser attaches automatically and this code cannot
 * read. That absence is the point — compare `lib/api.ts`, which had to hold a
 * bearer token because a static site had no server to hold one for it.
 *
 * `ApiError` is imported rather than redefined: the whole repo pattern-matches
 * on `instanceof ApiError`, and the proxy passes the backend's envelope
 * through unchanged, so there is exactly one error shape to handle.
 */
import { ApiError } from "@/lib/api";

export { ApiError };

type RequestOptions = {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
};

/**
 * One call through the proxy.
 *
 * Note the trailing slash. `trailingSlash: true` in next.config.ts applies to
 * route handlers as well as pages, so `/api/fleet/jobs` would 308 to
 * `/api/fleet/jobs/` — correct, but a wasted round trip on every request.
 * Building the slash in here means the console never pays for it.
 */
export async function fleetRequest<T>(
  path: string,
  { method = "GET", body }: RequestOptions = {},
): Promise<T> {
  const clean = path.replace(/^\/+|\/+$/g, "");
  const [route, query] = clean.split("?");

  let response: Response;
  try {
    response = await fetch(`/api/fleet/${route}/${query ? `?${query}` : ""}`, {
      method,
      headers: body === undefined ? {} : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
      // The cookie is httpOnly, so it rides along automatically — but only
      // because this is same-origin, which is the proxy's whole reason to be.
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(
      "Could not reach the console. Check your connection.",
      0,
      "network_error",
    );
  }

  if (response.status === 204) return undefined as T;

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const error = (
      payload as {
        error?: {
          code?: string;
          message?: string;
          details?: Record<string, unknown>;
        };
      } | null
    )?.error;
    throw new ApiError(
      error?.message ?? `Request failed (${response.status}).`,
      response.status,
      error?.code ?? "http_error",
      error?.details ?? {},
    );
  }
  return payload as T;
}

export const sessionApi = {
  /** Sign in. The token never reaches this code — see app/api/session/route.ts. */
  signIn: (email: string, password: string) =>
    postJson("/api/session/", { email, password }),

  /** Sign out here *and* on the server, so the token stops working. */
  signOut: () => fetch("/api/session/", { method: "DELETE" }),

  /** Ask for a reset link. Answers the same way whether or not the address
   *  has an account — see app/api/password-reset/route.ts. */
  requestPasswordReset: (email: string) =>
    postJson<{ message: string }>("/api/password-reset/", { email }),

  /** Spend one. Signs in on success, the same way sign-in does — the token
   *  never reaches this code, only the account it belonged to. */
  confirmPasswordReset: (token: string, newPassword: string) =>
    postJson<{ user: unknown }>("/api/password-reset/confirm/", {
      token,
      new_password: newPassword,
    }),

  /** A one-shot, ~60s credential for the board's socket. */
  wsTicket: () => postJson<{ ticket: string; expires_in_s: number }>("/api/ws-ticket/"),
};

async function postJson<T = unknown>(url: string, body?: unknown): Promise<T> {
  const response = await fetch(url, {
    method: "POST",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
  });
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const error = (
      payload as {
        error?: {
          code?: string;
          message?: string;
          details?: Record<string, unknown>;
        };
      } | null
    )?.error;
    throw new ApiError(
      error?.message ?? `Request failed (${response.status}).`,
      response.status,
      error?.code ?? "http_error",
      error?.details ?? {},
    );
  }
  return payload as T;
}

/* ---------------------------------------------------------------- types ---
   Hand-maintained mirrors of the backend schemas, as the repo already does
   elsewhere. Only the fields the console renders — a full mirror would be a
   second source of truth to keep in step.
   -------------------------------------------------------------------------- */

export type { BoardRider, BoardJob, BoardState } from "@/lib/live/board-state";

export type JobExceptions = {
  unassigned: BoardJobRow[];
  late: BoardJobRow[];
  stuck: BoardJobRow[];
  failed: BoardJobRow[];
  /** Distinct jobs, not the sum of the buckets — a job can be in two. */
  total: number;
};

export type BoardJobRow = {
  id: string;
  status: string;
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  dropoff_address: string;
  dropoff_lat: number;
  dropoff_lng: number;
  recipient_name: string;
  recipient_phone: string;
  total_fare: number;
  rider_id: string | null;
  rider_name: string | null;
  created_at: string;
};

export type JobPage = { total: number; items: BoardJobRow[] };

/** `POST /fleet/jobs` — the job books either way; `rider_unavailable_reason`
 *  is set only when a `rider_id` was sent and it didn't stick (they'd gone
 *  offline, taken another job, or otherwise stopped being assignable in the
 *  gap between the picker loading and this request landing). */
export type JobBookResult = {
  delivery: JobDetail;
  rider_unavailable_reason: string | null;
};

export type JobEvent = {
  status: string;
  lat: number | null;
  lng: number | null;
  note: string | null;
  created_at: string;
};

/** `GET /fleet/jobs/{id}` — the list row, opened up. */
export type JobDetail = BoardJobRow & {
  base_fare: number;
  distance_km: number;
  distance_fee: number;
  service_fee: number;
  package_size: string;
  package_description: string | null;
  payment_method: string;
  payment_status: string;
  scheduled_at: string | null;
  stop_count: number;
  sender_name: string | null;
  sender_phone: string | null;
  rider_phone: string | null;
  events: JobEvent[];
};

export type PlaceSuggestion = {
  place_id: string;
  title: string;
  subtitle: string;
};

export type ResolvedPlace = { address: string; lat: number; lng: number };

/** One `{row, field, message}` the backend refused an import over. */
export type ImportRowError = {
  row: number;
  field: string | null;
  message: string;
};

export type FleetAccount = {
  id: string;
  email: string;
  company: string;
  email_verified: boolean;
  /** What this person may do. The console hides what the backend would refuse. */
  role?: "owner" | "dispatcher" | "viewer";
};


/* ------------------------------------------------------------- riders --- */

export type Rider = {
  user_id: string;
  name: string | null;
  phone: string;
  joined_at: string;
  is_online: boolean;
  vehicle: string | null;
  verification_status: string;
  is_banned: boolean;
  ban_reason: string | null;
  waitlisted: boolean;
  region_id: string | null;
  total_deliveries?: number;
  rating?: number | null;
};

export type RiderPage = { total: number; items: Rider[] };

export type EarningsRow = {
  user_id: string;
  name: string | null;
  phone: string;
  shifts: number;
  hours: number;
  shift_earnings: number;
  /** Not money — the fleet may pay per delivery, per hour or neither — but it
   *  is the number they check the wage against. */
  deliveries: number;
  unpaid_shifts: number;
  unpaid_earnings: number;
};

export type EarningsReport = {
  from_date: string;
  to_date: string;
  riders: EarningsRow[];
  total_earnings: number;
  total_unpaid: number;
};

/* ----------------------------------------------------------- settings --- */

/** 27 fields, all optional on the way in. Shapes mirror TenantSettingsRead. */
export type FleetSettings = Record<string, string | number | boolean | null>;

export type Region = {
  id: string;
  name: string;
  center_lat: number;
  center_lng: number;
  radius_km: number;
  is_active: boolean;
  rider_cap: number | null;
  rider_count?: number;
};

export type Integrations = {
  sms_provider: string;
  sms_api_key_set: boolean;
  sms_api_key_hint: string | null;
  maps_api_key_set: boolean;
  maps_api_key_hint: string | null;
  locationiq_api_key_set: boolean;
  locationiq_api_key_hint: string | null;
  ghanapost_resolver_url: string;
};

export type SenderId = {
  sender_id: string | null;
  status: "none" | "pending" | "approved" | "rejected";
  applied_at: string | null;
  fallback_sender_id: string;
};

/* ------------------------------------------------------------ billing --- */

export type TaxLine = { label: string; rate_bps: number; amount_minor: number };

export type Invoice = {
  id: string;
  number: string | null;
  status: string;
  currency: string;
  period_start: string;
  period_end: string;
  subscription_minor: number;
  overage_minor: number;
  pass_through_minor: number;
  subtotal_minor: number;
  tax_lines: TaxLine[];
  tax_total_minor: number;
  total_minor: number;
  settled_minor: number;
  issued_at: string | null;
  due_at: string | null;
};

export type Plan = {
  id: string;
  name: string;
  tier: string;
  price_minor: number;
  currency: string;
  billing_interval: string;
  included_dispatches: number | null;
  max_active_riders: number | null;
  max_console_seats: number | null;
};

export type BillingOverview = {
  billing_mode: "direct" | "reseller";
  tenant_status: string;
  plan: Plan | null;
  current: Invoice | null;
  provider_spend_minor: number;
  provider_budget_minor: number | null;
  payment_instructions: string | null;
};

/* --------------------------------------------------------------- team --- */

export type Member = {
  id: string;
  email: string;
  role: "owner" | "dispatcher" | "viewer";
  created_at: string;
  last_login_at: string | null;
  email_verified_at: string | null;
};

export type FleetSession = {
  id: string;
  token_prefix: string;
  created_at: string;
  last_seen_at: string | null;
  expires_at: string;
  user_agent: string | null;
};

export const fleetApi = {
  /** Who is signed in. The shell's only request. */
  me: () => fleetRequest<FleetAccount>("me"),

  /** Riders and jobs in one payload, so the dots and the queue cannot
   *  disagree about who is carrying what. */
  board: () => fleetRequest<import("@/lib/live/board-state").BoardState>("board"),

  overview: () => fleetRequest<Record<string, number>>("overview"),

  jobs: (params?: { status?: string; q?: string; limit?: number; offset?: number }) =>
    fleetRequest<JobPage>(`jobs${query(params)}`),

  job: (id: string) => fleetRequest<JobDetail>(`jobs/${id}`),

  exceptions: () => fleetRequest<JobExceptions>("jobs/exceptions"),

  createJob: (body: Record<string, unknown>) =>
    fleetRequest<JobBookResult>("jobs", { method: "POST", body }),

  assign: (jobId: string, riderId: string) =>
    fleetRequest<JobDetail>(`jobs/${jobId}/assign`, {
      method: "POST",
      body: { rider_id: riderId },
    }),

  /** Back to the pool, keeping the job, its history and the recipient's
   *  tracking link. Not a cancel — see the confirm copy on the board. */
  unassign: (jobId: string) =>
    fleetRequest<JobDetail>(`jobs/${jobId}/unassign`, { method: "POST" }),

  redispatch: (jobId: string) =>
    fleetRequest<JobDetail>(`jobs/${jobId}/redispatch`, { method: "POST" }),

  /** Kill the job. Unlike unassign, this ends the recipient's tracking too. */
  cancel: (jobId: string) =>
    fleetRequest<JobDetail>(`jobs/${jobId}/cancel`, { method: "POST" }),

  /** Addresses, resolved as *this* fleet — see the console router's note on
   *  why the public /places routes cannot be used here. */
  addresses: (q: string) =>
    fleetRequest<PlaceSuggestion[]>(`places/autocomplete${query({ q })}`),

  resolveAddress: (placeId: string) =>
    fleetRequest<ResolvedPlace>(`places/resolve${query({ place_id: placeId })}`),


  /* -- riders ------------------------------------------------------------ */

  riders: (params?: { q?: string; limit?: number; offset?: number }) =>
    fleetRequest<RiderPage>(`riders${query(params)}`),

  rider: (userId: string) => fleetRequest<Rider>(`riders/${userId}`),

  banRider: (userId: string, reason: string) =>
    fleetRequest<Rider>(`riders/${userId}/ban`, {
      method: "POST",
      body: { reason },
    }),

  unbanRider: (userId: string) =>
    fleetRequest<Rider>(`riders/${userId}/unban`, { method: "POST" }),

  /** The report that replaced payouts. No money moves through us. */
  earnings: (from: string, to: string) =>
    fleetRequest<EarningsReport>(
      `riders/earnings${query({ from, to, format: "json" })}`,
    ),

  markPaid: (userId: string, from: string, to: string) =>
    fleetRequest<{ shifts: number; amount: number }>(
      `riders/${userId}/earnings/mark-paid`,
      { method: "POST", body: { from_date: from, to_date: to } },
    ),

  /* -- settings ---------------------------------------------------------- */

  settings: () => fleetRequest<FleetSettings>("settings"),

  updateSettings: (patch: FleetSettings) =>
    fleetRequest<FleetSettings>("settings", { method: "PATCH", body: patch }),

  /** The audit trail behind the settings form. Same shape the admin console
   *  reads, because it is the same table. */
  settingsHistory: () =>
    fleetRequest<import("@/lib/admin-api").TenantSettingsChange[]>(
      "settings/history",
    ),

  regions: () => fleetRequest<Region[]>("regions"),

  createRegion: (body: Record<string, unknown>) =>
    fleetRequest<Region>("regions", { method: "POST", body }),

  updateRegion: (id: string, body: Record<string, unknown>) =>
    fleetRequest<Region>(`regions/${id}`, { method: "PATCH", body }),

  integrations: () => fleetRequest<Integrations>("integrations"),

  /** Write-only: an empty string clears a key, omission leaves it alone. */
  updateIntegrations: (body: Record<string, string>) =>
    fleetRequest<Integrations>("integrations", { method: "PUT", body }),

  senderId: () => fleetRequest<SenderId>("comms/sender-id"),

  applyForSenderId: (senderId: string) =>
    fleetRequest<SenderId>("comms/sender-id", {
      method: "PUT",
      body: { sender_id: senderId },
    }),

  /* -- billing ----------------------------------------------------------- */

  billing: () => fleetRequest<BillingOverview>("billing"),

  invoices: () => fleetRequest<Invoice[]>("billing/invoices"),

  invoice: (id: string) => fleetRequest<Invoice>(`billing/invoices/${id}`),

  /* -- team -------------------------------------------------------------- */

  members: () => fleetRequest<Member[]>("members"),

  invite: (email: string, role: string) =>
    fleetRequest<Member>("members", { method: "POST", body: { email, role } }),

  setRole: (id: string, role: string) =>
    fleetRequest<Member>(`members/${id}`, { method: "PATCH", body: { role } }),

  removeMember: (id: string) =>
    fleetRequest<void>(`members/${id}`, { method: "DELETE" }),

  /** This user's own signed-in browsers — the "laptop in a taxi" screen. */
  sessions: () => fleetRequest<FleetSession[]>("sessions"),

  revokeSession: (id: string) =>
    fleetRequest<void>(`sessions/${id}`, { method: "DELETE" }),

  importJobs: (content: string) =>
    fleetRequest<{ created: number; delivery_ids: string[] }>("jobs/import", {
      method: "POST",
      body: { content },
    }),
};

function query(params?: Record<string, string | number | undefined>): string {
  if (!params) return "";
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "") search.set(key, String(value));
  }
  const out = search.toString();
  return out ? `?${out}` : "";
}
