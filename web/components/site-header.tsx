"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Icon, SomaMark } from "@/components/icons";
import { nav, site } from "@/content/site";

/**
 * Sticky header.
 *
 * Two states rather than a blurred glass bar: transparent over the hero drench
 * (light marks on the field) and solid white with a hairline once the page has
 * scrolled past it. Glassmorphism is banned by DESIGN.md, and a hard state
 * swap is easier to read outdoors anyway.
 */
export function SiteHeader({
  /** False on pages with no drench hero behind the bar — it stays solid there. */
  overHero = true,
}: {
  overHero?: boolean;
}) {
  const [scrolled, setScrolled] = useState(false);
  const [open, setOpen] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);
  const solid = scrolled || !overHero;

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [open]);

  const light = !solid && !open;

  return (
    <header
      className={`fixed inset-x-0 top-0 z-30 transition-[background-color,border-color,box-shadow] duration-300 ease-[var(--ease-out-quart)] ${
        light
          ? "on-field border-b border-transparent bg-transparent text-on-field"
          : "border-b border-border bg-surface text-ink"
      }`}
    >
      <div className="page flex h-20 items-center justify-between gap-6">
        <Link
          href="/#top"
          className="flex items-center gap-2.5 rounded-md py-2"
          aria-label={`${site.name} — home`}
        >
          <SomaMark className={light ? "text-signal-bright" : "text-signal"} />
          <span className="text-[1.375rem] font-extrabold tracking-[-0.035em]">
            {site.name}
          </span>
        </Link>

        <nav aria-label="Primary" className="hidden lg:block">
          <ul className="flex items-center gap-8">
            {nav.map((item) => (
              <li key={item.href}>
                <a
                  href={item.href}
                  // py-3.5 lifts the hit area to 46px inside the 80px bar.
                  className={`block py-3.5 text-small font-semibold transition-colors duration-150 ${
                    light
                      ? "text-on-field-secondary hover:text-on-field"
                      : "text-secondary hover:text-ink"
                  }`}
                >
                  {item.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>

        <div className="flex items-center gap-2">
          <Link
            href="/contact"
            className={`hidden h-11 items-center rounded-button px-5 text-small font-bold transition-[transform,background-color] duration-200 ease-[var(--ease-out-quart)] active:scale-[0.97] sm:inline-flex ${
              light
                ? "bg-signal-bright text-field hover:bg-[#5ce49f]"
                : "bg-signal text-white hover:bg-[#00693c]"
            }`}
          >
            Book a walkthrough
          </Link>

          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            aria-controls="mobile-menu"
            aria-label={open ? "Close menu" : "Open menu"}
            className={`grid h-11 w-11 place-items-center rounded-field border transition-colors duration-200 lg:hidden ${
              light
                ? "border-field-line-hi text-on-field"
                : "border-border text-ink"
            }`}
          >
            <span className="relative block h-4 w-5" aria-hidden="true">
              <span
                className={`absolute left-0 block h-[2px] w-full rounded-full bg-current transition-transform duration-300 ease-[var(--ease-out-quart)] ${
                  open ? "top-[7px] rotate-45" : "top-[2px]"
                }`}
              />
              <span
                className={`absolute left-0 block h-[2px] w-full rounded-full bg-current transition-transform duration-300 ease-[var(--ease-out-quart)] ${
                  open ? "top-[7px] -rotate-45" : "top-[12px]"
                }`}
              />
            </span>
          </button>
        </div>
      </div>

      <div
        id="mobile-menu"
        ref={panelRef}
        hidden={!open}
        className="border-t border-border bg-surface text-ink lg:hidden"
      >
        <nav aria-label="Mobile" className="page py-4">
          <ul className="flex flex-col">
            {nav.map((item) => (
              <li key={item.href} className="border-b border-divider last:border-0">
                <a
                  href={item.href}
                  onClick={() => setOpen(false)}
                  className="flex items-center justify-between py-4 text-lead font-bold tracking-[-0.02em]"
                >
                  {item.label}
                  <Icon name="chevronRight" size={20} className="text-muted" />
                </a>
              </li>
            ))}
          </ul>
          <Link
            href="/contact"
            onClick={() => setOpen(false)}
            className="mt-4 flex h-14 items-center justify-center gap-2 rounded-button bg-signal text-body font-bold text-white shadow-[0_10px_22px_rgba(0,128,72,0.28)]"
          >
            Book a walkthrough
            <Icon name="arrowRight" size={20} strokeWidth={2.2} />
          </Link>
        </nav>
      </div>
    </header>
  );
}
