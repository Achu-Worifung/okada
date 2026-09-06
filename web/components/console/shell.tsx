"use client";

/**
 * The fleet console's chrome.
 *
 * Distinct from `components/app-shell.tsx` in exactly one way, and it is the
 * way that matters: the developer dashboard switches panels inside one
 * document, so its navigation is a tablist; the console switches **pages**, so
 * its navigation is links. A tablist that navigates announces a panel it is
 * about to reveal, moments before the document is replaced instead — which is
 * a lie to a screen reader and a broken back button for everyone.
 *
 * Everything else — the sticky bar, the account menu, the badge, the
 * breakpoint — comes from `components/shell-parts.tsx`, so there is one
 * account menu rather than two that drift.
 *
 * The mark links to `/`, which on a fleet's subdomain is that fleet's board.
 * It is labelled with the fleet's own name for the same reason the colours are
 * theirs: this console is not our product wearing their logo, it is theirs.
 */

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Icon } from "@/components/icons";
import type { IconName } from "@/components/icons";
import { Badge, ShellHeader, useIsDesktop } from "@/components/shell-parts";
import { fleetApi, sessionApi } from "@/lib/fleet-api";
import { CONSOLE_LOGIN } from "@/lib/console-session";
import { isUnder, samePath } from "@/lib/paths";

type Destination = {
  href: string;
  label: string;
  icon: IconName;
  /** True where a child route should still light the parent up. */
  match?: (pathname: string) => boolean;
  /** Shown only to an owner. The backend enforces it regardless. */
  owner?: boolean;
};

const DESTINATIONS: Destination[] = [
  { href: "/console/board", label: "Board", icon: "grid" },
  {
    href: "/console/jobs",
    label: "Jobs",
    icon: "package",
    // A job's detail page is still "Jobs" as far as the nav is concerned.
    match: (path) => isUnder(path, "/console/jobs"),
  },
  { href: "/console/riders", label: "Riders", icon: "bike" },
  {
    href: "/console/settings",
    label: "Settings",
    icon: "bolt",
    match: (path) => isUnder(path, "/console/settings"),
    // Owner-only on the server too. Hidden here rather than shown and
    // refused: a dispatcher does not need to discover a page that would 403,
    // and the backend is still what actually decides.
    owner: true,
  },
  { href: "/console/billing", label: "Billing", icon: "receipt", owner: true },
  { href: "/console/team", label: "Team", icon: "users", owner: true },
];

export function ConsoleShell({
  fleetName,
  email,
  role,
  children,
}: {
  fleetName: string;
  /** Both resolved on the server — see the note in app/console/layout.tsx. */
  email: string;
  role: string | null;
  children: React.ReactNode;
}) {
  const desktop = useIsDesktop();
  const router = useRouter();
  const pathname = usePathname();
  const [exceptions, setExceptions] = useState(0);

  // The badge on Jobs. Slow, because it is a count in a nav bar, not the
  // exceptions strip itself — that lives on the board and polls at its own rate.
  useEffect(() => {
    let alive = true;
    const read = () =>
      fleetApi
        .exceptions()
        .then((data) => alive && setExceptions(data.total))
        .catch(() => {});
    read();
    const id = window.setInterval(read, 120_000);
    return () => {
      alive = false;
      window.clearInterval(id);
    };
  }, []);

  async function signOut() {
    // Server-side first: a cleared cookie with a live token behind it is the
    // appearance of signing out, which is worse than not offering it.
    await sessionApi.signOut().catch(() => {});
    router.replace(CONSOLE_LOGIN);
  }

  // `samePath`, not `===`: `trailingSlash: true` means the live pathname is
  // `/console/board/` while the href is `/console/board`, and comparing them
  // directly leaves the current page unmarked — no underline, and nothing for
  // a screen reader to announce as current.
  // Until /fleet/me answers, show only what everybody can see. Flashing
  // Billing and Team and then removing them would read as something breaking.
  const destinations = DESTINATIONS.filter(
    (destination) => !destination.owner || role === "owner",
  );

  const isCurrent = (destination: Destination) =>
    destination.match?.(pathname) ?? samePath(pathname, destination.href);

  return (
    <>
      <div className="sticky top-0 z-30 border-b border-border bg-surface">
        <ShellHeader
          title={fleetName}
          email={email || "—"}
          links={[]}
          onSignOut={signOut}
          home={{ href: "/", label: `${fleetName} board` }}
        />

        {desktop && (
          <div className="page mx-auto max-w-[calc(64rem+2*var(--space-gutter))]">
            <nav aria-label="Console" className="-mb-px flex gap-6">
              {destinations.map((destination) => {
                const current = isCurrent(destination);
                return (
                  <Link
                    key={destination.href}
                    href={destination.href}
                    aria-current={current ? "page" : undefined}
                    className={`-mb-px flex items-center gap-2 border-b-2 pb-3 pt-1 text-small font-bold transition-colors duration-150 ${
                      current
                        ? "border-signal text-ink"
                        : "border-transparent text-secondary hover:text-ink"
                    }`}
                  >
                    {destination.label}
                    {destination.href === "/console/jobs" && exceptions > 0 ? (
                      <Badge selected={current} count={exceptions} />
                    ) : null}
                  </Link>
                );
              })}
            </nav>
          </div>
        )}
      </div>

      {/* pb clears the fixed bottom nav on a phone; md drops both. */}
      <main
        id="main"
        className="page mx-auto max-w-[calc(64rem+2*var(--space-gutter))] pb-28 md:pb-16"
        style={{ scrollPaddingTop: "5rem" }}
      >
        {children}
      </main>

      {!desktop && (
        <nav
          aria-label="Console"
          // Full-bleed, so it takes the insets on three sides itself: the
          // bottom for the home indicator, the sides for a landscape notch.
          className="fixed inset-x-0 bottom-0 z-30 flex border-t border-divider bg-surface pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] pr-[env(safe-area-inset-right)]"
        >
          {destinations.map((destination) => {
            const current = isCurrent(destination);
            return (
              <Link
                key={destination.href}
                href={destination.href}
                aria-current={current ? "page" : undefined}
                className={`flex h-16 flex-1 flex-col items-center justify-center gap-1 transition-colors duration-150 ${
                  current ? "text-signal" : "text-muted"
                }`}
              >
                <span className="relative">
                  <Icon
                    name={destination.icon}
                    size={22}
                    strokeWidth={current ? 2.2 : 1.9}
                  />
                  {destination.href === "/console/jobs" && exceptions > 0 ? (
                    <span className="absolute -right-2.5 -top-1.5">
                      <Badge selected={false} count={exceptions} />
                    </span>
                  ) : null}
                </span>
                {/* Label always visible: status is never carried by colour
                    alone, and a first-time dispatcher shouldn't have to learn
                    two glyphs. */}
                <span className="text-micro font-bold">{destination.label}</span>
              </Link>
            );
          })}
        </nav>
      )}
    </>
  );
}
