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
/** One photo from an item's gallery — keyed by image, not by item. */
export const itemImageUrl = (id: string) =>
  `${API_BASE_URL}/stores/items/images/${id}`;

/** How an attribute's values are picked — mirrors the backend's AttributeType. */
export const ATTRIBUTE_TYPES = [
  { value: "select", label: "List of values" },
  { value: "color", label: "Colour swatches" },
  { value: "text", label: "Free text" },
] as const;
export type AttributeType = (typeof ATTRIBUTE_TYPES)[number]["value"];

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

/** One stretch of a weekday the store trades in. Times are `HH:MM`; `24:00` is
 *  the midnight that ends the day. Sent back normalized — never overlapping,
 *  never crossing midnight (a late night arrives as two windows). */
export type OpeningHours = {
  /** 0 = Monday, 6 = Sunday. */
  weekday: number;
  opens_at: string;
  closes_at: string;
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
  /** The master switch the seller flips to start (or stop) trading at all. */
  is_open: boolean;
  /** Whether a customer can order *right now* — the switch narrowed by the
   *  opening hours and any pause. This is what "Open"/"Closed" means. */
  is_open_now: boolean;
  is_deliverable: boolean;
  /** Whether the weekly hours below decide when the store trades. */
  hours_enabled: boolean;
  hours: OpeningHours[];
  /** A pause that expires by itself, as an ISO instant. */
  closed_until: string | null;
  /** When trading next starts / stops. Null when it doesn't apply — see the
   *  backend's `opens_next` / `closes_next`. */
  opens_next: string | null;
  closes_next: string | null;
  created_at: string;
};

/**
 * Fill in the fields an older API doesn't send yet.
 *
 * The dashboard is a static export: it is built once, served from a CDN, and
 * talks to whatever version of the API is deployed at the time. So the two
 * ship independently, and the browser holding a build that is newer than the
 * API is a normal Tuesday rather than an exotic failure — a cached page, a
 * rolling deploy, or a developer whose local API is behind the branch.
 *
 * Before this, one absent field took the whole Store tab down: `hours` came
 * back `undefined`, `for (const w of undefined)` threw inside a `useState`
 * initialiser, and React unmounted the tree to a runtime error overlay. A
 * seller whose API is a version behind should see a store page without a
 * schedule on it, not a blank screen.
 *
 * Every default is the "feature is off" reading, never an invented state: no
 * hours, not following a schedule, not paused. `is_open_now` falls back to the
 * master switch, which is exactly what "open now" meant before hours existed.
 */
function asStore(store: Store): Store {
  return {
    ...store,
    hours: Array.isArray(store.hours) ? store.hours : [],
    hours_enabled: store.hours_enabled ?? false,
    is_open_now: store.is_open_now ?? store.is_open,
    closed_until: store.closed_until ?? null,
    opens_next: store.opens_next ?? null,
    closes_next: store.closes_next ?? null,
  };
}

export type StoreUpdate = {
  name?: string;
  description?: string | null;
  category?: StoreCategory | null;
  address?: string | null;
  lat?: number | null;
  lng?: number | null;
  is_open?: boolean;
  hours_enabled?: boolean;
  /** Replaces the whole week — always send the full schedule. */
  hours?: OpeningHours[];
};

/** A reusable option set the store's items can vary by — "Size", "Colour". */
export type Attribute = {
  id: string;
  store_id: string;
  name: string;
  type: AttributeType;
  options: string[];
  created_at: string;
};

export type AttributeInput = {
  name: string;
  type: AttributeType;
  options: string[];
};

/** A named bundle of attributes, so "Apparel" ticks Size + Colour at once. */
export type AttributeGroup = {
  id: string;
  store_id: string;
  name: string;
  attributes: Attribute[];
  created_at: string;
};

export type AttributeGroupInput = {
  name: string;
  attribute_ids: string[];
};

/** Which attributes an item comes in, and the values ticked for each. */
export type ItemAttributeSelection = {
  attribute_id: string | null;
  name: string;
  type: AttributeType;
  selected: string[];
};

export type ItemImage = { id: string; position: number };

/** Photos shared by every variant they cover — one set per colour, typically. */
export type ItemImageSet = {
  id: string;
  label: string;
  position: number;
  images: ItemImage[];
};

/** One buyable combination of an item's ticked values. */
export type Variant = {
  id: string;
  item_id: string;
  sku: string;
  option_values: Record<string, string>;
  price: number;
  /** null = stock isn't being counted, which is not the same as none left. */
  stock: number | null;
  is_active: boolean;
  position: number;
  image_set_id: string | null;
  /** "black · M" — the combination named the way it was ticked. */
  label: string;
  in_stock: boolean;
  /** True for the counter a flat item materializes to hold its stock. Not an
   *  option anyone picks, and never shown as one. */
  is_default: boolean;
};

export type VariantInput = {
  sku: string;
  option_values: Record<string, string>;
  price: number;
  stock?: number | null;
  is_active?: boolean;
  image_set_id?: string | null;
};

export type StoreItem = {
  id: string;
  store_id: string;
  name: string;
  description: string | null;
  /** With variants this is the "from" price; each variant carries its own. */
  price: number;
  photo_path: string | null;
  category: StoreCategory | null;
  is_available: boolean;
  low_stock_at: number;
  created_at: string;
  attribute_selection: ItemAttributeSelection[];
  variants: Variant[];
  image_sets: ItemImageSet[];
  /** null when nothing is counted. For a flat item that does count, this is
   *  the count — there is one row holding it. */
  total_stock: number | null;
  /** Whether a customer has a choice to make. False for a flat item even when
   *  it carries a stock counter, which is a variant but not an option. */
  has_options: boolean;
};

export type StoreItemInput = {
  name: string;
  description?: string | null;
  price: number;
  category?: StoreCategory | null;
  is_available?: boolean;
  low_stock_at?: number;
  /** How many of a flat item are on the shelf; null to stop counting. Only for
   *  items with no options — one that has them is counted per option, and the
   *  API refuses both at once. Omitting it leaves the count alone. */
  stock?: number | null;
  /** Sending either replaces the whole set — the editor always sends the full
   *  matrix it is showing. Omit both for the quick inline edits. */
  attribute_selection?: ItemAttributeSelection[];
  variants?: VariantInput[];
  image_sets?: { id?: string | null; label: string }[];
};

/* ------------------------------------------------------------- overview ---
   The dashboard's opening screen, in one request. Revenue is the shop's own
   takings (the item subtotal) — the delivery fare belongs to the rider and the
   platform — and cancelled orders count as orders but not as money.
   -------------------------------------------------------------------------- */

export type SellerStats = {
  revenue: {
    today: number;
    month: number;
    all_time: number;
    /** % against the same slice of last month; null in the first month. */
    change: number | null;
  };
  orders: { total: number; today: number; active: number };
  catalog: { items: number; hidden: number; variants: number };
  status_breakdown: Partial<Record<OrderStatus, number>>;
  revenue_by_month: { month: string; total: number }[];
  orders_by_day: { day: string; orders: number; total: number }[];
  top_items: { name: string; option: string; quantity: number; revenue: number }[];
  low_stock: {
    item_id: string;
    variant_id: string;
    name: string;
    option: string;
    stock: number;
    threshold: number;
  }[];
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

  getStore: (token: string) =>
    apiRequest<Store>("/seller/store", { token }).then(asStore),

  updateStore: (token: string, body: StoreUpdate) =>
    apiRequest<Store>("/seller/store", { method: "PUT", body, token }).then(
      asStore,
    ),

  /** Stop taking orders for a while. Omit `until` to come back at the next
   *  opening the schedule has — which needs opening hours switched on. */
  pauseStore: (token: string, until?: string) =>
    apiRequest<Store>("/seller/store/pause", {
      method: "POST",
      body: { until: until ?? null },
      token,
    }).then(asStore),

  resumeStore: (token: string) =>
    apiRequest<Store>("/seller/store/resume", { method: "POST", token }).then(
      asStore,
    ),

  uploadStoreLogo: (token: string, file: File) =>
    uploadRequest<Store>("/seller/store/logo", file, { token }).then(asStore),

  uploadStoreBanner: (token: string, file: File) =>
    uploadRequest<Store>("/seller/store/banner", file, { token }).then(asStore),

  deleteStoreLogo: (token: string) =>
    apiRequest<Store>("/seller/store/logo", { method: "DELETE", token }).then(
      asStore,
    ),

  deleteStoreBanner: (token: string) =>
    apiRequest<Store>("/seller/store/banner", { method: "DELETE", token }).then(
      asStore,
    ),

  uploadItemPhoto: (token: string, id: string, file: File) =>
    uploadRequest<StoreItem>(`/seller/items/${id}/photo`, file, { token }),

  /** Add a photo to an item's gallery. Omit `setId` to start a new set — the
   *  response carries its id for the next upload of the same colour. */
  addItemImage: (
    token: string,
    id: string,
    file: File,
    { setId, label = "" }: { setId?: string | null; label?: string } = {},
  ) => {
    const query = new URLSearchParams();
    if (setId) query.set("set_id", setId);
    if (label) query.set("label", label);
    const suffix = query.toString() ? `?${query}` : "";
    return uploadRequest<StoreItem>(
      `/seller/items/${id}/images${suffix}`,
      file,
      { token, method: "POST" },
    );
  },

  deleteItemImage: (token: string, id: string, imageId: string) =>
    apiRequest<StoreItem>(`/seller/items/${id}/images/${imageId}`, {
      method: "DELETE",
      token,
    }),

  stats: (token: string) => apiRequest<SellerStats>("/seller/stats", { token }),

  listAttributes: (token: string) =>
    apiRequest<Attribute[]>("/seller/attributes", { token }),

  createAttribute: (token: string, body: AttributeInput) =>
    apiRequest<Attribute>("/seller/attributes", { method: "POST", body, token }),

  updateAttribute: (token: string, id: string, body: Partial<AttributeInput>) =>
    apiRequest<Attribute>(`/seller/attributes/${id}`, {
      method: "PUT",
      body,
      token,
    }),

  deleteAttribute: (token: string, id: string) =>
    apiRequest<void>(`/seller/attributes/${id}`, { method: "DELETE", token }),

  listAttributeGroups: (token: string) =>
    apiRequest<AttributeGroup[]>("/seller/attribute-groups", { token }),

  createAttributeGroup: (token: string, body: AttributeGroupInput) =>
    apiRequest<AttributeGroup>("/seller/attribute-groups", {
      method: "POST",
      body,
      token,
    }),

  updateAttributeGroup: (
    token: string,
    id: string,
    body: Partial<AttributeGroupInput>,
  ) =>
    apiRequest<AttributeGroup>(`/seller/attribute-groups/${id}`, {
      method: "PUT",
      body,
      token,
    }),

  deleteAttributeGroup: (token: string, id: string) =>
    apiRequest<void>(`/seller/attribute-groups/${id}`, {
      method: "DELETE",
      token,
    }),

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
