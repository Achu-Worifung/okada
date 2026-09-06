"use client";

/**
 * The pieces both signed-in shells are made of.
 *
 * There are two shells, and they are genuinely different: the developer
 * dashboard switches **panels in one document**, so its navigation is a
 * `role="tablist"` with a roving tabindex and an `aria-controls` panel; the
 * fleet console switches **pages**, so its navigation is a `<nav>` of links
 * with `aria-current="page"`. Rendering a tablist that navigates would tell
 * assistive tech there is a panel to reveal when in fact the document is about
 * to be replaced.
 *
 * What they share is everything else — the sticky bar, whose account this is,
 * the account menu and its Escape/outside-click behaviour, the badge, and the
 * breakpoint that decides whether navigation sits at the top or in the thumb
 * zone. That lives here, so there is one account menu rather than two that
 * drift apart.
 */

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { StatusChip } from "@/components/ui";
import { Icon, SomaMark } from "@/components/icons";
import type { IconName } from "@/components/icons";

/** A link in the account menu — where each console sends its own audience. */
export type ShellLink = { href: string; label: string; icon: IconName };

/**
 * Which navigation to render. Both are the same navigation semantically, so
 * only one may exist at a time — rendering both and hiding one with CSS would
 * put every destination in the accessibility tree twice.
 */
export function useIsDesktop(): boolean {
  const query = "(min-width: 768px)";
  const [matches, setMatches] = useState(() =>
    typeof window === "undefined" ? true : window.matchMedia(query).matches,
  );
  useEffect(() => {
    const mql = window.matchMedia(query);
    const onChange = () => setMatches(mql.matches);
    onChange();
    mql.addEventListener("change", onChange);
    return () => mql.removeEventListener("change", onChange);
  }, []);
  return matches;
}

/** The count on a destination. The job queue and the exceptions strip use it. */
export function Badge({ count, selected }: { count: number; selected: boolean }) {
  return (
    <span
      className={`inline-flex h-5 min-w-5 items-center justify-center rounded-full px-1.5 text-micro font-bold tabular-nums ${
        selected ? "bg-signal text-white" : "bg-tint text-tint-ink"
      }`}
    >
      {count}
      <span className="sr-only"> to work on</span>
    </span>
  );
}

/**
 * The top row: the mark, whose account this is, and the account menu.
 *
 * `home` is configurable because the two shells mean different things by it.
 * On the developer dashboard it is the marketing site; on a fleet's console
 * subdomain everything is the console, so "/" is that fleet's board — and
 * labelling it "OkadaDrop home" there would name our brand on a white-labelled
 * product, which is the one thing this console must not do.
 */
export function ShellHeader({
  title,
  status,
  email,
  accountNote,
  links,
  onSignOut,
  home = { href: "/", label: "OkadaDrop home" },
}: {
  title: string;
  status?: { tone: "live" | "neutral"; label: string };
  email: string;
  accountNote?: string;
  links: readonly ShellLink[];
  onSignOut: () => void;
  home?: { href: string; label: string };
}) {
  return (
    <div className="page mx-auto flex h-16 max-w-[calc(64rem+2*var(--space-gutter))] items-center justify-between gap-4">
      <div className="flex min-w-0 items-center gap-3">
        <Link
          href={home.href}
          aria-label={home.label}
          className="flex-none text-signal transition-opacity duration-150 hover:opacity-80"
        >
          <SomaMark />
        </Link>
        <span
          aria-hidden="true"
          className="hidden h-6 w-px flex-none bg-divider sm:block"
        />
        <div className="flex min-w-0 items-center gap-2.5">
          {/* The account's own name is the page title now — there is no
              separate title band for it to be repeated in. */}
          <h1 className="min-w-0 truncate text-body font-extrabold tracking-[-0.02em] text-ink">
            {title}
          </h1>
          {status && (
            <span className="flex-none">
              <StatusChip tone={status.tone}>{status.label}</StatusChip>
            </span>
          )}
        </div>
      </div>

      <AccountMenu
        email={email}
        note={accountNote}
        links={links}
        onSignOut={onSignOut}
      />
    </div>
  );
}

/* ----------------------------------------------------------------- account --- */

function AccountMenu({
  email,
  note,
  links,
  onSignOut,
}: {
  email: string;
  note?: string;
  links: readonly ShellLink[];
  onSignOut: () => void;
}) {
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const firstItemRef = useRef<HTMLAnchorElement>(null);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: MouseEvent) => {
      if (!wrapRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      buttonRef.current?.focus();
    };
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKey);
    firstItemRef.current?.focus();
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div ref={wrapRef} className="relative flex-none">
      <button
        ref={buttonRef}
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className="inline-flex h-11 items-center gap-2 rounded-field px-2.5 text-small font-bold text-secondary transition-colors duration-150 hover:bg-soft hover:text-ink sm:px-3"
      >
        <span className="grid h-7 w-7 flex-none place-items-center rounded-full bg-soft text-micro font-extrabold uppercase text-slate">
          {email.slice(0, 1)}
        </span>
        <span className="hidden sm:inline">Account</span>
        <Icon
          name="chevronDown"
          size={16}
          strokeWidth={2.4}
          className={`transition-transform duration-200 ease-[var(--ease-out-quart)] ${
            open ? "rotate-180" : ""
          }`}
        />
      </button>

      {open && (
        <div
          role="menu"
          aria-label="Account"
          className="absolute right-0 top-[calc(100%+6px)] z-40 w-72 rounded-card border border-border bg-surface py-2 animate-[soma-fade-in_160ms_var(--ease-out-quart)] motion-reduce:animate-none"
        >
          <p className="truncate px-4 pb-1 pt-1 text-micro text-muted">{email}</p>
          {note && (
            <p className="truncate px-4 pb-2 font-mono text-micro text-muted">
              {note}
            </p>
          )}
          <div className="my-1 h-px bg-divider" />
          {links.map((link, index) => (
            <a
              key={link.href}
              ref={index === 0 ? firstItemRef : undefined}
              role="menuitem"
              href={link.href}
              className="flex items-center gap-2.5 px-4 py-2.5 text-small font-bold text-ink transition-colors duration-150 hover:bg-soft"
            >
              <Icon
                name={link.icon}
                size={17}
                strokeWidth={2}
                className="text-slate"
              />
              {link.label}
            </a>
          ))}
          <div className="my-1 h-px bg-divider" />
          <button
            role="menuitem"
            type="button"
            onClick={() => {
              setOpen(false);
              onSignOut();
            }}
            className="flex w-full items-center gap-2.5 px-4 py-2.5 text-left text-small font-bold text-ink transition-colors duration-150 hover:bg-soft"
          >
            <Icon name="logout" size={17} strokeWidth={2} className="text-slate" />
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
