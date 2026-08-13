/**
 * The browser's client for the seller dashboard.
 *
 * Mirrors `lib/api.ts` (the developer portal): a self-serve email+password
 * account whose session token lives in this browser's localStorage and is sent
 * straight to the OkadaDrop backend, so the Next server never sees a credential
 * and the page can be served as static HTML like the rest of the site.
 */

import {
  API_BASE_URL,
  ApiError,
  apiRequest,
  uploadRequest,
  type VerificationSent,
} from "@/lib/api";

export { API_BASE_URL, ApiError };
export type { VerificationSent };

/** The fixed marketplace taxonomy — mirrors the backend's StoreCategory enum. */
export const STORE_CATEGORIES = [
  "restaurant",
  "grocery",
  "pharmacy",
  "electronics",
  "fashion",
  "home",
  "other",
] as const;
export type StoreCategory = (typeof STORE_CATEGORIES)[number];

/** Public URL for a store's logo/banner (tokenless serve routes). */
export const storeLogoUrl = (id: string) => `${API_BASE_URL}/stores/${id}/logo`;
export const storeBannerUrl = (id: string) =>
  `${API_BASE_URL}/stores/${id}/banner`;
export const itemPhotoUrl = (id: string) =>
  `${API_BASE_URL}/stores/items/${id}/photo`;

/** Where the seller session token lives — its own key, separate from the
 *  developer portal's, so the two dashboards don't clobber each other. */
const TOKEN_KEY = "soma.seller.token";

export function readSellerToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function writeSellerToken(token: string | null): void {
  if (typeof window === "undefined") return;
  try {
    if (token === null) window.localStorage.removeItem(TOKEN_KEY);
    else window.localStorage.setItem(TOKEN_KEY, token);
  } catch {
    /* storage blocked — the dashboard still works, just won't survive reload */
  }
}

/* ---------------------------------------------------------------- types ---
   Mirrors of the backend's response models — see app/modules/sellers,
   app/modules/stores and app/modules/orders. Only the fields the dashboard
   renders.
   -------------------------------------------------------------------------- */

export type Seller = {
  id: string;
  email: string;
  phone: string | null;
  created_at: string;
  last_login_at: string | null;
  /** Whether the address has been confirmed. Opening the store is gated on it. */
  email_verified: boolean;
  email_verified_at: string | null;
};

export type SellerAuthResponse = {
  access_token: string;
  token_type: string;
  seller: Seller;
};

export type Store = {
  id: string;
  seller_id: string;
  name: string;
  description: string | null;
  logo_path: string | null;
  banner_path: string | null;
  category: StoreCategory | null;
  address: string | null;
  lat: number | null;
  lng: number | null;
  region_id: string | null;
  is_open: boolean;
  is_deliverable: boolean;
  created_at: string;
};

export type StoreUpdate = {
  name?: string;
  description?: string | null;
  category?: StoreCategory | null;
  address?: string | null;
  lat?: number | null;
  lng?: number | null;
  is_open?: boolean;
};

export type StoreItem = {
  id: string;
  store_id: string;
  name: string;
  description: string | null;
  price: number;
  photo_path: string | null;
  category: StoreCategory | null;
  is_available: boolean;
  created_at: string;
};

export type StoreItemInput = {
  name: string;
  description?: string | null;
  price: number;
  category?: StoreCategory | null;
  is_available?: boolean;
};

export type OrderStatus =
  | "placed"
  | "accepted"
  | "preparing"
  | "ready"
  | "out_for_delivery"
  | "delivered"
  | "cancelled";

export type OrderItem = {
  id: string;
  store_item_id: string | null;
  name: string;
  unit_price: number;
  quantity: number;
  line_total: number;
};

/** A place-search result, before it has been resolved to coordinates. */
export type PlaceSuggestion = {
  place_id: string;
  title: string;
  subtitle: string;
};

/** A suggestion resolved to a pin: formatted address + coordinates. */
export type ResolvedPlace = {
  address: string;
  lat: number;
  lng: number;
};

export type OrderEvent = {
  status: OrderStatus;
  note: string | null;
  created_at: string;
};

export type Order = {
  id: string;
  customer_id: string;
  store_id: string | null;
  store_name: string;
  status: OrderStatus;
  item_subtotal: number;
  delivery_fare: number;
  total: number;
  payment_method: "cash" | "paystack";
  payment_status: "pending" | "paid" | "failed" | "refunded";
  dropoff_address: string;
  dropoff_lat: number;
  dropoff_lng: number;
  recipient_name: string;
  recipient_phone: string;
  note: string | null;
  delivery_id: string | null;
  created_at: string;
  items: OrderItem[];
  events: OrderEvent[];
};

export const sellerApi = {
  register: (body: { email: string; password: string; store_name: string }) =>
    apiRequest<SellerAuthResponse>("/seller/register", { method: "POST", body }),

  login: (body: { email: string; password: string }) =>
    apiRequest<SellerAuthResponse>("/seller/login", { method: "POST", body }),

  me: (token: string) => apiRequest<Seller>("/seller/me", { token }),

  confirmEmail: (token: string) =>
    apiRequest<Seller>("/seller/verify-email", {
      method: "POST",
      body: { token },
    }),

  resendVerification: (token: string) =>
    apiRequest<VerificationSent>("/seller/verify-email/send", {
      method: "POST",
      token,
    }),

  updateProfile: (
    token: string,
    body: { email?: string; phone?: string | null },
  ) => apiRequest<Seller>("/seller/me", { method: "PUT", body, token }),

  changePassword: (
    token: string,
    body: { current_password: string; new_password: string },
  ) =>
    apiRequest<void>("/seller/me/password", { method: "POST", body, token }),

  getStore: (token: string) => apiRequest<Store>("/seller/store", { token }),

  updateStore: (token: string, body: StoreUpdate) =>
    apiRequest<Store>("/seller/store", { method: "PUT", body, token }),

  uploadStoreLogo: (token: string, file: File) =>
    uploadRequest<Store>("/seller/store/logo", file, { token }),

  uploadStoreBanner: (token: string, file: File) =>
    uploadRequest<Store>("/seller/store/banner", file, { token }),

  uploadItemPhoto: (token: string, id: string, file: File) =>
    uploadRequest<StoreItem>(`/seller/items/${id}/photo`, file, { token }),

  listItems: (token: string) =>
    apiRequest<StoreItem[]>("/seller/items", { token }),

  createItem: (token: string, body: StoreItemInput) =>
    apiRequest<StoreItem>("/seller/items", { method: "POST", body, token }),

  updateItem: (token: string, id: string, body: Partial<StoreItemInput>) =>
    apiRequest<StoreItem>(`/seller/items/${id}`, { method: "PUT", body, token }),

  deleteItem: (token: string, id: string) =>
    apiRequest<void>(`/seller/items/${id}`, { method: "DELETE", token }),

  listOrders: (
    token: string,
    { status, limit = 40 }: { status?: OrderStatus; limit?: number } = {},
  ) => {
    const query = new URLSearchParams({ limit: String(limit) });
    if (status) query.set("order_status", status);
    return apiRequest<Order[]>(`/seller/orders?${query}`, { token });
  },

  /**
   * Place search — the same provider the app's senders search with, so a store
   * pin and a delivery destination are resolved by one geocoder. Public: these
   * two endpoints take no session, which is what lets the store's pickup point
   * be set by searching rather than by typing two decimals.
   */
  searchPlaces: (query: string, near?: { lat: number; lng: number }) => {
    const params = new URLSearchParams({ q: query });
    if (near) {
      params.set("lat", String(near.lat));
      params.set("lng", String(near.lng));
    }
    return apiRequest<PlaceSuggestion[]>(`/places/autocomplete?${params}`);
  },

  resolvePlace: (placeId: string) =>
    apiRequest<ResolvedPlace>(
      `/places/resolve?place_id=${encodeURIComponent(placeId)}`,
    ),

  accept: (token: string, id: string) =>
    apiRequest<Order>(`/seller/orders/${id}/accept`, { method: "POST", token }),

  prepare: (token: string, id: string) =>
    apiRequest<Order>(`/seller/orders/${id}/prepare`, { method: "POST", token }),

  ready: (token: string, id: string) =>
    apiRequest<Order>(`/seller/orders/${id}/ready`, { method: "POST", token }),

  cancel: (token: string, id: string) =>
    apiRequest<Order>(`/seller/orders/${id}/cancel`, { method: "POST", token }),
};
