/**
 * The browser's client for the OkadaDrop backend.
 *
 * Only the fleet console talks to the API — every other page on this site is
 * static. It points at the same REST base the mobile app uses
 * (`API_BASE_URL` there, `NEXT_PUBLIC_API_BASE_URL` here), so one running
 * backend serves the app, the Partner API and this dashboard.
 */

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000/api/v1";

/**
 * Where the *partner portal's* session token lives.
 *
 * These stay, and the pivot plan was wrong to say they would go. Slice 8's
 * plan promised deleting them "once the console screens replace them" — and the
 * console screens did, with an httpOnly cookie the browser cannot read (see
 * `lib/session.ts`). But `components/developers/dashboard.tsx` is the *partner*
 * portal, which the pivot keeps and re-scopes to shippers, and a shipper's
 * dashboard is a client-held bearer token by design: it is the same credential
 * their server sends, held by the same person, and there is nothing for a
 * server-side session to protect that a key in their own hands does not.
 *
 * The distinction worth keeping straight: a *fleet operator's* console session
 * is opaque, revocable and never readable by JavaScript, because removing a
 * dispatcher has to take effect on their next request. A *partner's* API
 * credential is theirs to hold.
 *
 * Deliberately not a cookie: it is only ever read by this page's own
 * JavaScript, never sent to the Next server.
 */
const TOKEN_KEY = "soma.developer.token";

export function readToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    // Storage can be blocked outright (private mode, embedded webview). The
    // dashboard still works, it just won't survive a reload.
    return null;
  }
}

export function writeToken(token: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (token === null) window.localStorage.removeItem(TOKEN_KEY);
    else window.localStorage.setItem(TOKEN_KEY, token);
  } catch {
    /* see readToken */
  }
}

/** An error the API returned in its envelope, or a failure to reach it at all. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    /**
     * The `details` object from the backend's error envelope.
     *
     * Carried because some errors are not one sentence. The CSV import
     * refuses a whole file and returns `details.errors` — a row, a field and
     * a message for each bad line — and dropping it left the console saying
     * "fix these rows and upload again" with no rows named, which is the
     * least useful possible version of a per-row error report.
     */
    readonly details: Record<string, unknown> = {},
  ) {
    super(message);
    this.name = "ApiError";
  }

  /** A 401 means the session is gone — the caller signs the developer out. */
  get isUnauthorized(): boolean {
    return this.status === 401;
  }
}

type RequestOptions = {
  method?: "GET" | "POST" | "PUT" | "DELETE";
  body?: unknown;
  token?: string | null;
};

/**
 * One request. Unwraps the backend's `{"error": {code, message}}` envelope into
 * an {@link ApiError} so callers only ever handle one error shape.
 */
export async function apiRequest<T>(
  path: string,
  { method = "GET", body, token }: RequestOptions = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: {
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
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
    const envelope = (payload as { error?: { code?: string; message?: string } } | null)
      ?.error;
    throw new ApiError(
      envelope?.message ?? `Request failed (${response.status}).`,
      response.status,
      envelope?.code ?? "http_error",
    );
  }

  return payload as T;
}

/**
 * A multipart file upload (PUT). Kept separate from {@link apiRequest} because
 * the browser must set the multipart boundary itself — we never set
 * Content-Type here. Unwraps the same error envelope.
 */
export async function uploadRequest<T>(
  path: string,
  file: File,
  {
    token,
    field = "file",
    // PUT by default because most uploads here *replace* one image (a logo, a
    // banner, an item's photo). A gallery is the exception: each upload adds
    // one more photo, which is a POST.
    method = "PUT",
  }: { token?: string | null; field?: string; method?: "PUT" | "POST" } = {},
): Promise<T> {
  const form = new FormData();
  form.append(field, file);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}) },
      body: form,
    });
  } catch {
    throw new ApiError(
      `Could not reach the API at ${API_BASE_URL}. Check that the backend is running.`,
      0,
      "network_error",
    );
  }

  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const envelope = (payload as { error?: { code?: string; message?: string } } | null)
      ?.error;
    throw new ApiError(
      envelope?.message ?? `Upload failed (${response.status}).`,
      response.status,
      envelope?.code ?? "http_error",
    );
  }
  return payload as T;
}

/* ---------------------------------------------------------------- types ---
   Mirrors of the backend's response models — see app/modules/developers and
   app/modules/api_keys. Only the fields the dashboard renders.
   -------------------------------------------------------------------------- */

export type Developer = {
  id: string;
  email: string;
  company: string;
  created_at: string;
  last_login_at: string | null;
  /** Whether the address has been confirmed. Minting a key is gated on it. */
  email_verified: boolean;
  email_verified_at: string | null;
};

/** The ack from "send me the link again" — enough to say what to look for. */
export type VerificationSent = {
  email: string;
  expires_in_hours: number;
};

/** Which portal a confirmation link belongs to. Carried in the link's query
 *  string. One audience today; the discriminator stays because the backend
 *  sends it and the next portal — a fleet owner inviting a dispatcher — needs
 *  exactly this shape again. */
export type VerifyAudience = "fleet";

export type AuthResponse = {
  access_token: string;
  token_type: string;
  // The backend calls this `user` (FleetAuthResponse.user) — the same shape
  // `/fleet/me` returns bare. It is not `developer`: reading that key gave
  // `undefined`, and the dashboard then crashed on `developer.email_verified`.
  user: Developer;
};

export type ApiKey = {
  id: string;
  label: string;
  key_prefix: string;
  webhook_url: string | null;
  revoked_at: string | null;
  last_used_at: string | null;
  created_at: string;
};

/** Returned once, at issue time. The only moment `api_key` exists anywhere. */
export type IssuedApiKey = {
  id: string;
  label: string;
  api_key: string;
  key_prefix: string;
  webhook_url: string | null;
  webhook_secret: string | null;
};

export type WebhookConfig = {
  webhook_url: string | null;
  webhook_secret: string | null;
};

export type Delivery = {
  id: string;
  status: string;
  pickup_address: string;
  dropoff_address: string;
  recipient_name: string;
  total_fare: number;
  created_at: string;
};

/* --------------------------------------------------------- public tracking ---
   The PII-redacted view a tracking-link holder sees. Mirrors the backend's
   PublicTrackingRead (app/modules/tracking/schemas.py). No token required —
   the delivery id is itself the unguessable tracking reference.
   -------------------------------------------------------------------------- */

export type DeliveryStatus =
  | "pending"
  | "accepted"
  | "picked_up"
  | "in_transit"
  | "delivered"
  | "cancelled"
  | "expired";

export type StopStatus = "pending" | "in_transit" | "delivered";

export type TrackingEvent = {
  status: DeliveryStatus;
  note: string | null;
  lat: number | null;
  lng: number | null;
  created_at: string;
};

export type TrackingStop = {
  sequence: number;
  dropoff_address: string;
  dropoff_lat: number;
  dropoff_lng: number;
  recipient_name: string;
  status: StopStatus;
  delivered_at: string | null;
  /** Cumulative minutes until the rider reaches this drop; null when not live. */
  eta_min: number | null;
};

export type TrackingRider = {
  name: string | null;
  vehicle: string | null;
  rating: number | null;
  /** The rider's live position — present only while the trip is in flight and
   *  their app is reporting. Null otherwise, including after the drop. */
  lat: number | null;
  lng: number | null;
};

export type PublicTracking = {
  reference: string;
  status: DeliveryStatus;
  package_size: "small" | "medium" | "large";
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  dropoff_address: string;
  dropoff_lat: number;
  dropoff_lng: number;
  recipient_name: string;
  scheduled_at: string | null;
  created_at: string;
  /** Minutes to the final drop (this delivery's recipient); null when not live. */
  eta_min: number | null;
  rider: TrackingRider | null;
  events: TrackingEvent[];
  stops: TrackingStop[];
  /**
   * Whose delivery this is.
   *
   * The page a recipient opens belongs to the fleet, not to us — they are the
   * customer of our customer's customer and have no reason to have heard of
   * us. Carried on this payload rather than fetched separately because the
   * endpoint has already resolved the fleet in order to read the delivery.
   */
  fleet: {
    slug: string;
    display_name: string;
    logo_url: string | null;
    primary_color: string | null;
    support_phone: string | null;
  } | null;
};

/** A delivery id, tolerant of a pasted "SOMA-xxxxxxxx" reference or a full
 *  tracking URL — we pull the last id/hex-looking token out of whatever the
 *  user pastes. Returns the trimmed candidate; the API validates the rest. */
export function normalizeTrackingInput(raw: string): string {
  const trimmed = raw.trim();
  // A pasted tracking URL — take the id segment.
  const urlMatch = trimmed.match(/track\/([^/?#]+)/i);
  if (urlMatch) return urlMatch[1];
  return trimmed;
}

export const trackingApi = {
  get: (deliveryId: string) =>
    apiRequest<PublicTracking>(
      `/track/${encodeURIComponent(deliveryId)}/public`,
    ),
};

export const developerApi = {
  register: (body: { email: string; password: string; company: string }) =>
    apiRequest<AuthResponse>("/fleet/register", { method: "POST", body }),

  login: (body: { email: string; password: string }) =>
    apiRequest<AuthResponse>("/fleet/login", { method: "POST", body }),

  me: (token: string) => apiRequest<Developer>("/fleet/me", { token }),

  /** Spend a confirmation link. No session — the mail is routinely read on a
   *  different device from the one that signed up. */
  confirmEmail: (token: string) =>
    apiRequest<Developer>("/fleet/verify-email", {
      method: "POST",
      body: { token },
    }),

  resendVerification: (token: string) =>
    apiRequest<VerificationSent>("/fleet/verify-email/send", {
      method: "POST",
      token,
    }),

  listKeys: (token: string) => apiRequest<ApiKey[]>("/fleet/keys", { token }),

  createKey: (token: string, body: { label: string; webhook_url?: string | null }) =>
    apiRequest<IssuedApiKey>("/fleet/keys", { method: "POST", body, token }),

  revokeKey: (token: string, id: string) =>
    apiRequest<ApiKey>(`/developer/keys/${id}`, { method: "DELETE", token }),

  setWebhook: (token: string, id: string, webhook_url: string | null) =>
    apiRequest<WebhookConfig>(`/developer/keys/${id}/webhook`, {
      method: "PUT",
      body: { webhook_url },
      token,
    }),

  listDeliveries: (token: string) =>
    apiRequest<Delivery[]>("/fleet/deliveries?limit=10", { token }),


};
