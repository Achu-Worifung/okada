"use client";

import { useEffect } from "react";

declare global {
  interface Window {
    __somaRevealFallback?: ReturnType<typeof setTimeout>;
  }
}

/**
 * Owns the scroll-reveal observer.
 *
 * The inline script in layout.tsx sets `data-anim="on"` before first paint, so
 * above-the-fold elements are already hidden and never flash in. It touches
 * nothing React renders, so hydration stays clean; this component adds the
 * `is-in` classes only after hydration, which is why the two are split.
 *
 * The script also arms a fallback timer that strips `data-anim` if this
 * component never mounts (hydration failure, JS error, bot). Clearing it here
 * is what says "the reveal is under control".
 */
export function ScrollReveal() {
  useEffect(() => {
    if (window.__somaRevealFallback) {
      clearTimeout(window.__somaRevealFallback);
      window.__somaRevealFallback = undefined;
    }

    const root = document.documentElement;
    if (root.getAttribute("data-anim") !== "on") return;

    const els = Array.from(document.querySelectorAll<HTMLElement>(".reveal"));
    if (!("IntersectionObserver" in window)) {
      els.forEach((el) => el.classList.add("is-in"));
      return;
    }

    const io = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          entry.target.classList.add("is-in");
          io.unobserve(entry.target);
        }
      },
      { rootMargin: "0px 0px -6% 0px", threshold: 0.06 }
    );

    els.forEach((el) => io.observe(el));
    return () => io.disconnect();
  }, []);

  return null;
}
