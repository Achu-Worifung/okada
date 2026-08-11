"use client";

import { useEffect, useRef, useState } from "react";
import { StatusChip } from "@/components/developers/ui";
import { Icon, SomaMark } from "@/components/icons";
import type { IconName } from "@/content/site";

/**
 * Chrome for the *signed-in* seller dashboard.
 *
 * The dashboard used to wear the marketing site's shell, which stacked four
 * horizontal bands before any content: the public nav (Features / FAQ / Get the
 * app — for people who are not sellers), a title band repeating the page name
 * and its first-run intro, the store's own header row, and then the tabs. On a
 * 390px phone the first order card sat roughly 600px down, so a seller checking
 * their queue between customers scrolled past a pitch for the app they were
 * already using.
 *
 * Signed in, this is a tool, not a page of the website. One sticky bar carries
 * identity (whose store, open or closed) and the account menu; navigation sits
 * in that same bar on desktop and drops to the thumb zone on a phone, matching
 * the three-tab bottom nav the OkadaDrop app itself uses (DESIGN.md §5).
 *
 * The signed-*out* view keeps the site shell on purpose — that visitor is
 * deciding whether to sell, and the marketing nav is genuinely useful to them.
 */

export type ShellTab<Id extends string> = {
  id: Id;
  label: string;
  icon: IconName;
  /** Shown on the tab as a count. Orders uses it; nothing else does yet. */
  badge?: number;
};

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

export function StoreShell<Id extends string>({
  storeName,
  isOpen,
  email,
  tabs,
  current,
  onSelect,
  onSignOut,
  children,
}: {
  storeName: string;
  isOpen: boolean;
  email: string;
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

  const tabId = (id: Id) => `store-tab-${id}`;

  return (
    <>
      <div className="sticky top-0 z-30 border-b border-border bg-surface">
        {/* Same column as the panel below (`page` caps at 1200, the content at
            64rem) so the mark, the tabs and the first card share one left edge
            instead of missing it by 28px. */}
        <div className="page mx-auto flex h-16 max-w-[calc(64rem+2*var(--space-gutter))] items-center justify-between gap-4">
          <div className="flex min-w-0 items-center gap-3">
            <a
              href="/"
              aria-label="OkadaDrop home"
              className="flex-none text-signal transition-opacity duration-150 hover:opacity-80"
            >
              <SomaMark />
            </a>
            <span
              aria-hidden="true"
              className="hidden h-6 w-px flex-none bg-divider sm:block"
            />
            <div className="flex min-w-0 items-center gap-2.5">
              {/* The store's name is the page title now — there is no separate
                  title band for it to be repeated in. */}
              <h1 className="min-w-0 truncate text-body font-extrabold tracking-[-0.02em] text-ink">
                {storeName}
              </h1>
              <span className="flex-none">
                <StatusChip tone={isOpen ? "live" : "neutral"}>
                  {isOpen ? "Open" : "Closed"}
                </StatusChip>
              </span>
            </div>
          </div>

          <AccountMenu email={email} onSignOut={onSignOut} />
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
                    aria-controls="store-tabpanel"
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
                    {tab.badge ? <Badge selected={selected} count={tab.badge} /> : null}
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
          id="store-tabpanel"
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
          className="fixed inset-x-0 bottom-0 z-30 flex border-t border-divider bg-surface pb-[env(safe-area-inset-bottom)]"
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
                aria-controls="store-tabpanel"
                tabIndex={selected ? 0 : -1}
                onKeyDown={onTabKeyDown}
                onClick={() => onSelect(tab.id)}
                className={`flex h-16 flex-1 flex-col items-center justify-center gap-1 transition-colors duration-150 ${
                  selected ? "text-signal" : "text-muted"
                }`}
              >
                <span className="relative">
                  <Icon name={tab.icon} size={22} strokeWidth={selected ? 2.2 : 1.9} />
                  {tab.badge ? (
                    <span className="absolute -right-2.5 -top-1.5">
                      <Badge selected={false} count={tab.badge} />
                    </span>
                  ) : null}
                </span>
                {/* Label always visible: status is never carried by colour
                    alone, and a first-time seller shouldn't have to learn
                    three glyphs. */}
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
      <span className="sr-only"> orders to work on</span>
    </span>
  );
}

/* ----------------------------------------------------------------- account --- */

function AccountMenu({
  email,
  onSignOut,
}: {
  email: string;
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
          className="absolute right-0 top-[calc(100%+6px)] z-40 w-64 rounded-card border border-border bg-surface py-2 animate-[soma-fade-in_160ms_var(--ease-out-quart)] motion-reduce:animate-none"
        >
          <p className="truncate px-4 pb-2 pt-1 text-micro text-muted">{email}</p>
          <div className="my-1 h-px bg-divider" />
          <a
            ref={firstItemRef}
            role="menuitem"
            href="/contact#support"
            className="flex items-center gap-2.5 px-4 py-2.5 text-small font-bold text-ink transition-colors duration-150 hover:bg-soft"
          >
            <Icon name="phone" size={17} strokeWidth={2} className="text-slate" />
            Get help
          </a>
          <a
            role="menuitem"
            href="/"
            className="flex items-center gap-2.5 px-4 py-2.5 text-small font-bold text-ink transition-colors duration-150 hover:bg-soft"
          >
            <Icon name="chevronLeft" size={17} strokeWidth={2} className="text-slate" />
            OkadaDrop home
          </a>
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
