import type { Metadata } from "next";
import { Board } from "@/components/console/board/board";
import { ExceptionsStrip } from "@/components/console/board/exceptions";

/**
 * The live board — the screen this whole pivot is aimed at.
 *
 * A server component wrapping two client ones, which is the split that matters:
 * the fleet's colours come from `console/layout.tsx` on the server, so the page
 * is already wearing them before any of this hydrates. What is live — the dots,
 * the queue, the exceptions — is client-side, because it is fed by a socket.
 *
 * Exceptions sit **above** the board rather than on their own page. The
 * console's job is to show what is wrong, and a dispatcher who has to navigate
 * to find that out will find it out too late.
 */

export const metadata: Metadata = {
  title: "Live board",
  // The board is per-fleet, live and behind a session: there is nothing here
  // for a crawler to index and a tenant's screen names should never be
  // discoverable through search.
  robots: { index: false, follow: false },
};

export default function BoardPage() {
  return (
    // No <main> and no `page` wrapper: ConsoleShell provides both. A second
    // <main> inside the first is invalid, and assistive tech that offers
    // "skip to main content" would then have two places to land.
    <div className="py-8 sm:py-10">
      <header>
        <p className="text-micro font-bold uppercase tracking-[0.08em] text-signal">
          Console
        </p>
        <h1 className="mt-2 text-h2 text-ink">Live board</h1>
        <p className="measure mt-2 text-body text-secondary">
          Where your riders are, what is waiting, and what needs you.
        </p>
      </header>

      <div className="mt-6 space-y-6">
        <ExceptionsStrip />
        <Board />
      </div>
    </div>
  );
}
