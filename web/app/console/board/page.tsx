import { headers } from "next/headers";

/**
 * Placeholder for the live board.
 *
 * The board itself is the next slice; what this proves now is the runtime: a
 * request to `acme.<domain>/board` reaches a server component that knows which
 * fleet it is for, wearing that fleet's colours from the first byte.
 */
export default async function BoardPage() {
  const slug = (await headers()).get("x-tenant-slug");
  return (
    <main className="page py-16">
      <p className="text-micro font-bold uppercase tracking-[0.08em] text-signal">
        Console
      </p>
      <h1 className="mt-3 text-h2 text-ink">Live board</h1>
      <p className="measure mt-3 text-body text-secondary">
        Signed in to <strong>{slug}</strong>. The board arrives in the next
        slice; this page exists to prove the runtime resolves a fleet from its
        subdomain and themes the console on the server.
      </p>
    </main>
  );
}
