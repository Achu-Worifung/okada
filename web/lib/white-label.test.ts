import { readFileSync, existsSync, readdirSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { describe, expect, it } from "vitest";

/**
 * Nothing a fleet's customer sees may import our own identity.
 *
 * This exists because of a bug that shipped and was invisible. `content/site.ts`
 * holds our name, tagline, description and social links; `app/layout.tsx`
 * imported it for site metadata and a JSON-LD graph, and `app/not-found.tsx`
 * rendered our header and footer. Every route inherits both — so the tracking
 * page a fleet's customer opens carried our name **forty times** in its head,
 * and the fleet's own console carried it too. None of it was on screen. All of
 * it was in the bytes, and a curl or a "view source" would have found it.
 *
 * A rendered-output check would need a running server. This walks the import
 * graph instead, which is what actually went wrong: a module that reaches
 * `content/site` is a module that can print our name.
 */

const WEB = resolve(__dirname, "..");

/** Everything a fleet or its customers can see. */
const WHITE_LABEL_ENTRIES = [
  "app/layout.tsx", // the shell every one of them inherits
  "app/not-found.tsx", // bundled into every route's payload
  "app/console/layout.tsx",
  "app/track/[reference]/page.tsx",
];

/**
 * The 404 boundary is in the list rather than exempt from it.
 *
 * It is how this bug shipped: Next bundles the nearest `not-found` into every
 * route's payload, so a branded 404 put our header and footer inside the
 * tracking page and the console. It is now plain, and holding it to the same
 * rule as everything else is what keeps it that way.
 */
const RUNTIME_BRANCHED = new Set<string>();

const FORBIDDEN = ["@/content/site", "@/components/site-footer", "@/components/site-header"];

function resolveImport(specifier: string, fromFile: string): string | null {
  let base: string;
  if (specifier.startsWith("@/")) base = join(WEB, specifier.slice(2));
  else if (specifier.startsWith(".")) base = resolve(dirname(fromFile), specifier);
  else return null; // a package, not ours
  for (const candidate of [
    base,
    `${base}.ts`,
    `${base}.tsx`,
    join(base, "index.ts"),
    join(base, "index.tsx"),
  ]) {
    if (existsSync(candidate) && statSync(candidate).isFile()) return candidate;
  }
  return null;
}

/** Every module reachable from `entry`, and how we got there. */
function reachable(entry: string): Map<string, string[]> {
  const seen = new Map<string, string[]>();
  const queue: { file: string; path: string[] }[] = [
    { file: join(WEB, entry), path: [entry] },
  ];
  while (queue.length > 0) {
    const { file, path } = queue.shift()!;
    if (seen.has(file)) continue;
    seen.set(file, path);
    if (!existsSync(file)) continue;
    const source = readFileSync(file, "utf8");
    for (const match of source.matchAll(/from\s+["']([^"']+)["']/g)) {
      const specifier = match[1];
      const target = resolveImport(specifier, file);
      if (target && !seen.has(target)) {
        queue.push({ file: target, path: [...path, specifier] });
      }
    }
  }
  return seen;
}

describe("white-label surfaces", () => {
  for (const entry of WHITE_LABEL_ENTRIES) {
    it(`${entry} cannot reach our own branding`, () => {
      const graph = reachable(entry);
      const offenders: string[] = [];
      for (const [file, path] of graph) {
        const relative = file.slice(WEB.length + 1);
        if (RUNTIME_BRANCHED.has(relative)) continue;
        const source = existsSync(file) ? readFileSync(file, "utf8") : "";
        for (const forbidden of FORBIDDEN) {
          // A value import only. `import type` is erased at build and cannot
          // print anything — and after moving `IconName` to the icon set that
          // owns it, no white-label module has one of these left anyway.
          if (new RegExp(`import(?!\\s+type)[^;]*from \\s*["']${forbidden}["']`).test(source)) {
            offenders.push(`${relative} imports ${forbidden} — via ${path.join(" → ")}`);
          }
        }
      }
      expect(offenders).toEqual([]);
    });
  }

  it("our own pages still carry our identity", () => {
    // The other half of the rule. Stripping the branding from the marketing
    // site would satisfy every assertion above and be a different bug.
    const marketing = readFileSync(join(WEB, "app/(marketing)/layout.tsx"), "utf8");
    expect(marketing).toContain('from "@/content/site"');
    expect(marketing).toContain("jsonLd");
  });

  it("covers every console and tracking route", () => {
    // A new route under either tree inherits the layouts above, so the entries
    // stay correct as pages are added — but a *new layout* would not be
    // covered, and this is what notices one appearing.
    const layouts: string[] = [];
    const walk = (dir: string) => {
      for (const name of readdirSync(join(WEB, dir))) {
        const full = join(WEB, dir, name);
        if (statSync(full).isDirectory()) walk(join(dir, name));
        else if (name === "layout.tsx") layouts.push(join(dir, name));
      }
    };
    walk("app/console");
    walk("app/track");
    expect(layouts.sort()).toEqual(["app/console/layout.tsx"]);
  });
});
