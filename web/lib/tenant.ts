/**
 * Which fleet a request belongs to, read from the hostname.
 *
 * The console is served per tenant at `acme.<base>`, so the subdomain is the
 * tenant. This is the only place that decides that, and it is a pure function
 * so it can be tested without a server.
 *
 * The base domain is **configuration, not a constant**. The rename to Fleet OS
 * is a later slice and nothing here should hardcode a domain we may not own
 * yet; locally it is `localhost:3000`, which makes `acme.localhost:3000` work
 * with no hosts-file editing.
 */

/** Subdomains that are ours, not a customer's. */
const RESERVED = new Set(["www", "api", "admin", "app", "mail", "static"]);

/**
 * The tenant slug in `hostname`, or null when the request is for the apex, a
 * reserved name, or a host that is not under `baseDomain` at all.
 *
 * That last case matters: `Host` is attacker-controlled, so a header naming
 * `acme.evil.com` must not resolve to the tenant `acme`. Anything not actually
 * under our own domain has no tenant.
 */
export function tenantFromHostname(
  hostname: string | null | undefined,
  baseDomain: string,
): string | null {
  if (!hostname || !baseDomain) return null;

  // Port is part of the Host header locally (`acme.localhost:3000`) and the
  // base domain is configured with it, so compare both without one.
  const host = stripPort(hostname).toLowerCase();
  const base = stripPort(baseDomain).toLowerCase();

  if (host === base) return null; // the apex serves marketing
  if (!host.endsWith(`.${base}`)) return null; // not ours — no tenant

  const label = host.slice(0, -(base.length + 1));
  // Only a single label is a tenant. `a.b.<base>` is not `a.b`, and treating it
  // as one would let a nested host invent a slug.
  if (!label || label.includes(".")) return null;
  if (RESERVED.has(label)) return null;
  if (!/^[a-z0-9][a-z0-9-]{0,62}$/.test(label)) return null;

  return label;
}

function stripPort(value: string): string {
  // IPv6 literals are bracketed; nothing else here has a colon but a port.
  const trimmed = value.trim();
  if (trimmed.startsWith("[")) return trimmed;
  const colon = trimmed.lastIndexOf(":");
  return colon === -1 ? trimmed : trimmed.slice(0, colon);
}
