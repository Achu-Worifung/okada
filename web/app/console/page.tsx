import { redirect } from "next/navigation";

/**
 * A fleet's subdomain root.
 *
 * The middleware rewrites `acme.<domain>/` here, and a dispatcher who typed
 * their fleet's address wants the board — there is no console landing page
 * worth the click. Kept as a redirect rather than rendering the board at two
 * URLs, so there is one canonical address for a screen people bookmark.
 */
export default function ConsoleIndex() {
  redirect("/console/board");
}
