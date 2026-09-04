"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { StatusChip } from "@/components/developers/ui";
import { Icon, SomaMark } from "@/components/icons";
import type { IconName } from "@/content/site";

/**
 * Chrome for the site's *signed-in* consoles — the fleet console and the
 * developer dashboard.
 *
 * Both used to wear the marketing site's shell, which stacked four horizontal
 * bands before any content: the public nav (Features / FAQ / Get the app — for
 * people who are not signed in), a title band repeating the page name and its
 * intro, the console's own header row, and then the sections. On a 390px phone
 * the first row of real work sat roughly 600px down.
 *
 * Signed in, these are tools, not pages of the website. One sticky bar carries
 * identity (whose account, and whether it's live) and the account menu;
 * navigation sits in that same bar on desktop and drops to the thumb zone on a
 * phone, matching the three-tab bottom nav the OkadaDrop app itself uses
 * (DESIGN.md §5).
 *
 * The signed-*out* views keep the site shell on purpose — that visitor is
 * deciding whether to sign up, and the marketing nav is genuinely useful to
 * them.
 *
 * One shell rather than one per console: a fleet dispatcher and an API partner have
 * nothing in common, but the *chrome* they use has no reason to differ, and two
 * copies of a roving-tabindex tablist is two places for it to drift.
 */

export type ShellTab<Id extends string> = {
  id: Id;
  label: string;
  icon: IconName;
  /** Shown on the tab as a count. The job queue uses it. */
  badge?: number;
};

/** A link in the account menu — where each console sends its own audience. */
export type ShellLink = { href: string; label: string; icon: IconName };

/**
 * Which navigation to render. Both are the same tablist semantically, so only
 * one may exist at a time — rendering both and hiding one with CSS would put
 * six tabs in the accessibility tree, all claiming the same panel.
 */
function useIsDesktop(): boolean {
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

export function AppShell<Id extends string>({
  title,
  status,
  email,
  accountNote,
  links,
  tabs,
  current,
  onSelect,
  onSignOut,
  children,
}: {
  /** The account's own name — the store, or the company. This is the h1. */
  title: string;
  /** Whether this account can currently do the thing it exists to do. */
  status?: { tone: "live" | "neutral"; label: string };
  email: string;
  /** One line of environment detail under the email. The developer console
   *  puts the API base URL here; there's nowhere better for it now that the
   *  page has no bottom. */
  accountNote?: string;
  links: readonly ShellLink[];
  tabs: readonly ShellTab<Id>[];
  current: Id;
  onSelect: (id: Id) => void;
  onSignOut: () => void;
  children: React.ReactNode;
}) {
  const desktop = useIsDesktop();
  const tabRefs = useRef<(HTMLButtonElement | null)[]>([]);

  function onTabKeyDown(event: React.KeyboardEvent<HTMLButtonElement>) {
    const keys = ["ArrowRight", "ArrowLeft", "Home", "End"];
    if (!keys.includes(event.key)) return;
    event.preventDefault();
    const index = tabs.findIndex((tab) => tab.id === current);
    const next =
      event.key === "Home"
        ? 0
        : event.key === "End"
          ? tabs.length - 1
          : (index + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) %
            tabs.length;
    onSelect(tabs[next].id);
    tabRefs.current[next]?.focus();
  }

  const tabId = (id: Id) => `console-tab-${id}`;

  return (
    <>
      <div className="sticky top-0 z-30 border-b border-border bg-surface">
        {/* Same column as the panel below (`page` caps at 1200, the content at
            64rem) so the mark, the tabs and the first row share one left edge
            instead of missing it by 28px. */}
        <div className="page mx-auto flex h-16 max-w-[calc(64rem+2*var(--space-gutter))] items-center justify-between gap-4">
          <div className="flex min-w-0 items-center gap-3">
            <Link
              href="/"
              aria-label="OkadaDrop home"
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

        {desktop && (
          <div className="page mx-auto max-w-[calc(64rem+2*var(--space-gutter))]">
            <div
              role="tablist"
              aria-label="Dashboard sections"
              className="-mb-px flex gap-6"
            >
              {tabs.map((tab, index) => {
                const selected = tab.id === current;
                return (
                  <button
                    key={tab.id}
                    ref={(node) => {
                      tabRefs.current[index] = node;
                    }}
                    id={tabId(tab.id)}
                    role="tab"
                    type="button"
                    aria-selected={selected}
                    aria-controls="console-tabpanel"
                    tabIndex={selected ? 0 : -1}
                    onKeyDown={onTabKeyDown}
                    onClick={() => onSelect(tab.id)}
                    className={`-mb-px flex items-center gap-2 border-b-2 pb-3 pt-1 text-small font-bold transition-colors duration-150 ${
                      selected
                        ? "border-signal text-ink"
                        : "border-transparent text-secondary hover:text-ink"
                    }`}
                  >
                    {tab.label}
                    {tab.badge ? (
                      <Badge selected={selected} count={tab.badge} />
                    ) : null}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>

      {/* pb clears the fixed bottom nav on a phone; md drops both. */}
      <main
        id="main"
        className="page mx-auto max-w-[calc(64rem+2*var(--space-gutter))] py-8 pb-28 md:py-10 md:pb-16"
        // The bar above is sticky rather than fixed, so nothing needs a top
        // offset — but an in-page focus jump does.
        style={{ scrollPaddingTop: "5rem" }}
      >
        <div
          id="console-tabpanel"
          role="tabpanel"
          aria-labelledby={tabId(current)}
          tabIndex={-1}
        >
          {children}
        </div>
      </main>

      {!desktop && (
        <nav
          role="tablist"
          aria-label="Dashboard sections"
          // Full-bleed, so it takes the insets on three sides itself: the
          // bottom for the home indicator, the sides for a landscape notch.
          className="fixed inset-x-0 bottom-0 z-30 flex border-t border-divider bg-surface pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)]"
        >
          {tabs.map((tab, index) => {
            const selected = tab.id === current;
            return (
              <button
                key={tab.id}
                ref={(node) => {
                  tabRefs.current[index] = node;
                }}
                id={tabId(tab.id)}
                role="tab"
                type="button"
                aria-selected={selected}
                aria-controls="console-tabpanel"
                tabIndex={selected ? 0 : -1}
                onKeyDown={onTabKeyDown}
                onClick={() => onSelect(tab.id)}
                className={`flex h-16 flex-1 flex-col items-center justify-center gap-1 transition-colors duration-150 ${
                  selected ? "text-signal" : "text-muted"
                }`}
              >
                <span className="relative">
                  <Icon
                    name={tab.icon}
                    size={22}
                    strokeWidth={selected ? 2.2 : 1.9}
                  />
                  {tab.badge ? (
                    <span className="absolute -right-2.5 -top-1.5">
                      <Badge selected={false} count={tab.badge} />
                    </span>
                  ) : null}
                </span>
                {/* Label always visible: status is never carried by colour
                    alone, and a first-time user shouldn't have to learn three
                    glyphs. */}
                <span className="text-micro font-bold">{tab.label}</span>
              </button>
            );
          })}
        </nav>
      )}
    </>
  );
}

function Badge({ count, selected }: { count: number; selected: boolean }) {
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

/* ------------------------------------------------------------ bare states --- */

/** The bar alone, for the states that have no account to name yet. */
export function BareShell({
  onSignOut,
  children,
}: {
  onSignOut?: () => void;
  children: React.ReactNode;
}) {
  return (
    <>
      <div className="border-b border-border bg-surface">
        <div className="page flex h-16 items-center justify-between gap-4">
          <Link
            href="/"
            aria-label="OkadaDrop home"
            className="flex items-center gap-2.5 text-signal transition-opacity duration-150 hover:opacity-80"
          >
            <SomaMark />
            <span className="text-body font-extrabold tracking-[-0.02em] text-ink">
              OkadaDrop
            </span>
          </Link>
          {onSignOut && (
            <button
              type="button"
              onClick={onSignOut}
              className="inline-flex h-11 items-center gap-2 rounded-field px-3 text-small font-bold text-secondary transition-colors duration-150 hover:bg-soft hover:text-ink"
            >
              <Icon name="logout" size={17} strokeWidth={2} />
              Sign out
            </button>
          )}
        </div>
      </div>
      <main id="main" className="page">
        {children}
      </main>
    </>
  );
}

/**
 * The gap between "static HTML arrived" and "we know who you are".
 *
 * Deliberately shell-less: the alternative is to guess which of the two shells
 * to draw and swap it a moment later, and a header that changes shape under the
 * reader is worse than one that arrives a beat late.
 */
export function BootScreen({ label }: { label: string }) {
  return (
    <div className="page py-16">
      <div className="mx-auto max-w-[64rem]" aria-hidden="true">
        <div className="flex items-center gap-3">
          <SomaMark className="text-signal" />
          <div className="h-5 w-32 rounded-full bg-soft" />
        </div>
        <div className="mt-10 h-4 w-44 rounded-full bg-soft" />
        <div className="mt-6 h-44 w-full rounded-card border border-border" />
      </div>
      <p className="sr-only" role="status">
        {label}
      </p>
    </div>
  );
}

/**
 * "We're still signed in, we just couldn't reach the API." A dropped connection
 * is not a signed-out user, and showing a working account a "create an account"
 * form is the loudest way to make a network blip look like data loss.
 */
export function OfflineScreen({
  onRetry,
  onSignOut,
}: {
  onRetry: () => void;
  onSignOut: () => void;
}) {
  return (
    <BareShell onSignOut={onSignOut}>
      <div className="mx-auto max-w-[30rem] py-16 text-center">
        <span className="mx-auto grid h-12 w-12 place-items-center rounded-full bg-soft text-slate">
          <Icon name="signal" size={22} strokeWidth={2} />
        </span>
        <h1 className="mt-4 text-h3 text-ink">Can&rsquo;t reach OkadaDrop</h1>
        <p className="mt-2 text-body text-secondary">
          You&rsquo;re still signed in — we just couldn&rsquo;t load your
          account. Check your connection and try again.
        </p>
        <div className="mt-6 flex justify-center">
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex h-12 items-center justify-center gap-2 rounded-button bg-signal px-5 text-small font-bold text-white shadow-[0_10px_22px_rgba(0,128,72,0.28)] transition-[transform,background-color] duration-200 ease-[var(--ease-out-quart)] hover:bg-[#00693c] active:scale-[0.97]"
          >
            Try again
          </button>
        </div>
      </div>
    </BareShell>
  );
}
