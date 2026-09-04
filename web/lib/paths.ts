/**
 * Comparing console paths, given `trailingSlash: true`.
 *
 * `next.config.ts` keeps `trailingSlash: true` so every already-indexed public
 * URL stays exactly as indexed. The cost lands here: the console's real paths
 * are `/console/board/` and `/console/login/`, while the constants and link
 * hrefs that describe them are naturally written without the slash. Comparing
 * the two directly is wrong in a way that is easy to miss and expensive when
 * missed — it has already produced an infinite redirect on the login page and
 * a navigation bar where the current page never highlighted.
 *
 * So the comparison lives in one place, with tests, rather than being written
 * out a third time slightly differently.
 */

/** A path without its trailing slash. `/` keeps its own. */
export function trimSlash(path: string): string {
  return path.length > 1 && path.endsWith("/") ? path.slice(0, -1) : path;
}

/** Two paths that name the same page, slash or no slash. */
export function samePath(a: string, b: string): boolean {
  return trimSlash(a) === trimSlash(b);
}

/**
 * `path` is `prefix`, or a page beneath it.
 *
 * Segment-aware, which `String.startsWith` is not: `/console/jobsearch` starts
 * with `/console/jobs` and is not under it, so a nav built on `startsWith`
 * would light up "Jobs" on somebody else's page.
 */
export function isUnder(path: string, prefix: string): boolean {
  const a = trimSlash(path);
  const b = trimSlash(prefix);
  return a === b || a.startsWith(`${b}/`);
}
