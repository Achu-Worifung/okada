import { describe, expect, it } from "vitest";
import { tenantFromHostname } from "./tenant";

/**
 * Which fleet a request is for.
 *
 * The security-relevant case is the last block: `Host` is attacker-controlled,
 * so a hostname that merely *looks* like ours must not resolve to a tenant.
 */
describe("tenantFromHostname", () => {
  const base = "fleetos.app";

  it("reads the subdomain as the tenant", () => {
    expect(tenantFromHostname("acme.fleetos.app", base)).toBe("acme");
    expect(tenantFromHostname("kwame-couriers.fleetos.app", base)).toBe(
      "kwame-couriers",
    );
  });

  it("works locally without a hosts-file edit", () => {
    expect(tenantFromHostname("acme.localhost:3000", "localhost:3000")).toBe(
      "acme",
    );
  });

  it("is case-insensitive, because Host is", () => {
    expect(tenantFromHostname("ACME.FleetOS.app", base)).toBe("acme");
  });

  it("has no tenant on the apex", () => {
    expect(tenantFromHostname("fleetos.app", base)).toBeNull();
    expect(tenantFromHostname("fleetos.app:3000", base)).toBeNull();
  });

  it("does not invent a tenant from a name that is ours", () => {
    // Otherwise `www` is a fleet, and so is our own ops console.
    for (const reserved of ["www", "api", "admin", "app"]) {
      expect(tenantFromHostname(`${reserved}.fleetos.app`, base)).toBeNull();
    }
  });

  it("refuses a hostname that is not under our domain", () => {
    // The one that matters. `Host` is attacker-controlled: if this returned
    // "acme", anyone could name a tenant by sending a header, and the console
    // layout would fetch and render that fleet's branding.
    expect(tenantFromHostname("acme.evil.com", base)).toBeNull();
    expect(tenantFromHostname("fleetos.app.evil.com", base)).toBeNull();
    expect(tenantFromHostname("notfleetos.app", base)).toBeNull();
  });

  it("refuses a nested host rather than flattening it", () => {
    // `a.b.fleetos.app` is not the tenant "a.b", and treating it as one is how
    // a slug gets invented out of a wildcard certificate.
    expect(tenantFromHostname("a.b.fleetos.app", base)).toBeNull();
  });

  it("refuses anything that is not slug-shaped", () => {
    for (const bad of ["-acme", "ac_me", "acme!", "", " "]) {
      expect(tenantFromHostname(`${bad}.fleetos.app`, base)).toBeNull();
    }
  });

  it("has no tenant without a hostname or a base domain", () => {
    expect(tenantFromHostname(null, base)).toBeNull();
    expect(tenantFromHostname(undefined, base)).toBeNull();
    expect(tenantFromHostname("acme.fleetos.app", "")).toBeNull();
  });
});
