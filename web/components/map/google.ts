/* eslint-disable @typescript-eslint/no-explicit-any --
 * The Google Maps JS SDK is fetched at runtime (see `loadMaps` below) so the
 * site keeps its three runtime dependencies, which means there are no
 * @types/google.maps to annotate against. `any` here is the honest description
 * of a foreign object graph, and inventing interfaces for someone else's SDK
 * would be a fiction that drifts. Scoped to this file. */
"use client";

/**
 * The parts of a Google map that every map on this site shares.
 *
 * Extracted when the console's live board needed a second map. The two draw
 * completely different things — one trip with a rider on it, versus a whole
 * fleet — but they load the SDK the same way, wear the same tiles, and anchor
 * their marks with the same `OverlayView` trick. Duplicating that would mean
 * two loaders racing for one global, and two map styles that drift apart.
 *
 * **The map is optional, everywhere.** Nothing is added to package.json; the
 * SDK is fetched at runtime from `NEXT_PUBLIC_GOOGLE_MAPS_API_KEY`. With no key
 * — or a rejected one, or a blocked script — `useGoogleMaps` reports
 * `"unavailable"` and each caller renders the perfectly good page it had before
 * a map existed. That is a supported configuration, not a degraded one, which
 * matters more since Slice 6: Google is opt-in now, and a console that broke
 * without it would have quietly made it mandatory again.
 */

import { useEffect, useState } from "react";

/* Read statically so Next can inline it at build time. An empty or missing
   value is the "no SDK" case. */
const MAPS_API_KEY = process.env.NEXT_PUBLIC_GOOGLE_MAPS_API_KEY ?? "";

export type LoadState = "loading" | "ready" | "unavailable";

export type LatLngLiteral = { lat: number; lng: number };

/* The SDK's own types would mean a build dependency (@types/google.maps) for a
   script we load at runtime, so the handful of surfaces we touch are declared
   here instead. Everything else stays behind `any` on purpose — this is a
   foreign object graph, not our own. */
export type GMap = any;

declare global {
  interface Window {
    google?: any;
    /** Google calls this when the key is rejected (referrer restriction,
     *  billing off, revoked). Without it the SDK renders a dimmed, watermarked
     *  map that looks broken; we take the fallback instead. */
    gm_authFailure?: () => void;
    __somaMapsPromise?: Promise<void>;
    __somaMapsReady?: () => void;
  }
}

/** Quiet, brand-tinted tiles built from the `--color-map-*` tokens. */
export const MAP_STYLE = [
  { elementType: "geometry", stylers: [{ color: "#e9efea" }] },
  { elementType: "labels.icon", stylers: [{ visibility: "off" }] },
  { elementType: "labels.text.fill", stylers: [{ color: "#6a6f7b" }] },
  { elementType: "labels.text.stroke", stylers: [{ color: "#e9efea" }] },
  { featureType: "administrative", elementType: "geometry", stylers: [{ visibility: "off" }] },
  { featureType: "landscape.man_made", elementType: "geometry", stylers: [{ color: "#dfe8e0" }] },
  { featureType: "poi", stylers: [{ visibility: "off" }] },
  { featureType: "poi.park", elementType: "geometry", stylers: [{ color: "#cfe3d2" }, { visibility: "on" }] },
  { featureType: "road", elementType: "geometry", stylers: [{ color: "#ffffff" }] },
  { featureType: "road", elementType: "labels", stylers: [{ visibility: "simplified" }] },
  { featureType: "road.highway", elementType: "geometry", stylers: [{ color: "#ffffff" }] },
  { featureType: "transit", stylers: [{ visibility: "off" }] },
  { featureType: "water", elementType: "geometry", stylers: [{ color: "#cfd9e3" }] },
];

/**
 * Load the Maps SDK once per page, whatever the number of callers.
 *
 * The promise is parked on `window` rather than in a module variable so a React
 * Fast Refresh (which re-evaluates the module) doesn't append a second copy of
 * the script.
 */
function loadMaps(): Promise<void> {
  if (typeof window === "undefined") return Promise.resolve();
  if (window.google?.maps) return Promise.resolve();
  if (window.__somaMapsPromise) return window.__somaMapsPromise;

  window.__somaMapsPromise = new Promise<void>((resolve, reject) => {
    // `loading=async` means the script tag's own onload fires *before* the API
    // body is in place, so readiness comes from the documented callback — not
    // from onload, which would hand us a half-loaded `google.maps`.
    window.__somaMapsReady = () => {
      delete window.__somaMapsReady;
      resolve();
    };
    const script = document.createElement("script");
    script.src =
      "https://maps.googleapis.com/maps/api/js?" +
      new URLSearchParams({
        key: MAPS_API_KEY,
        loading: "async",
        v: "weekly",
        callback: "__somaMapsReady",
      });
    script.async = true;
    script.onerror = () => reject(new Error("maps"));
    document.head.appendChild(script);
  });
  return window.__somaMapsPromise;
}

/** `"ready"` only when a key is configured *and* the SDK actually arrived. */
export function useGoogleMaps(): LoadState {
  const [state, setState] = useState<LoadState>(() =>
    MAPS_API_KEY ? "loading" : "unavailable",
  );

  useEffect(() => {
    if (!MAPS_API_KEY) return;
    let alive = true;
    // A rejected key fails after the script loads, not during it.
    window.gm_authFailure = () => alive && setState("unavailable");
    loadMaps().then(
      () => alive && setState("ready"),
      () => {
        // Blocked by an extension, offline, bad network — the page is still
        // complete without us, so this stays silent.
        if (alive) setState("unavailable");
        delete window.__somaMapsPromise; // let a later mount retry
      },
    );
    return () => {
      alive = false;
    };
  }, []);

  return state;
}

/* ----------------------------------------------------------------- marks --- */

export type MarkKind =
  | "origin"
  | "destination"
  | "waypoint"
  | "rider"
  /** A rider with no job. Drawn distinctly because "who can I give work
   *  to" is the question a dispatcher is actually asking the board. */
  | "rider-idle"
  /** An unassigned job waiting for somebody. */
  | "job";

/** The DOM for one mark. Mirrors the app's marker set: a hollow ink ring for the
 *  pickup, a filled pin for the drop, and the green pip — the only live thing on
 *  the map — for the rider. */
export function markElement(kind: MarkKind, label?: string): HTMLElement {
  const el = document.createElement("div");
  el.className = `soma-mark soma-mark--${kind}`;
  if (kind === "rider" || kind === "rider-idle") {
    el.innerHTML = '<span class="soma-mark__pulse"></span><span class="soma-mark__core"></span>';
    el.setAttribute("aria-hidden", "true");
  } else {
    el.textContent = label ?? "";
  }
  return el;
}

/** Anchors a DOM node at a coordinate. `OverlayView` is the SDK's supported way
 *  to own the markup, and unlike `AdvancedMarkerElement` it needs no Map ID. */
export function createMarkOverlay(map: GMap, kind: MarkKind, label?: string) {
  const overlay = new window.google.maps.OverlayView();
  const el = markElement(kind, label);
  let position: any = null;

  overlay.onAdd = function () {
    // `overlayMouseTarget` keeps marks above the route line and clickable.
    this.getPanes().overlayMouseTarget.appendChild(el);
  };
  overlay.draw = function () {
    if (!position) return;
    const point = this.getProjection()?.fromLatLngToDivPixel(position);
    if (!point) return;
    el.style.transform = `translate(${point.x}px, ${point.y}px)`;
  };
  overlay.onRemove = () => el.remove();
  overlay.setMap(map);

  return {
    set(next: LatLngLiteral) {
      position = new window.google.maps.LatLng(next.lat, next.lng);
      overlay.draw();
    },
    destroy() {
      overlay.setMap(null);
    },
  };
}
