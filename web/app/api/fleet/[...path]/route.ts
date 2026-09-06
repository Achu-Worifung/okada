import { cookies, headers } from "next/headers";
import { API_BASE_URL, envelope } from "@/lib/backend";
import { SESSION_COOKIE } from "@/lib/session";

/**
 * One authenticated proxy for every `/fleet/*` call the console makes.
 *
 * What this buys, beyond hiding a token:
 *
 * **The browser never holds a credential.** An XSS on the console has nothing
 * to exfiltrate, and a cookie copied off a machine stops working the moment
 * the session is revoked.
 *
 * **CORS stops mattering.** The browser only ever talks to its own origin, so
 * the API's `cors_origins` no longer has to admit the console at all.
 *
 * **The tenant is cross-checked.** The middleware knows which fleet the
 * hostname named; the backend knows which fleet the session belongs to. If
 * they disagree, something is wrong and the answer is a 404 — never a 403,
 * which would confirm that the resource exists.
 */

const FORWARDED = ["content-type", "accept"];

async function proxy(request: Request, path: string[]) {
  const store = await cookies();
  const token = store.get(SESSION_COOKIE)?.value;
  if (!token) {
    return envelope(401, "unauthorized", "Sign in to continue.");
  }

  const incoming = await headers();
  const url = new URL(request.url);
  const target = `${API_BASE_URL}/fleet/${path.map(encodeURIComponent).join("/")}${url.search}`;

  const forwarded = new Headers();
  for (const name of FORWARDED) {
    const value = incoming.get(name);
    if (value) forwarded.set(name, value);
  }
  forwarded.set("Authorization", `Bearer ${token}`);

  let response: Response;
  try {
    response = await fetch(target, {
      method: request.method,
      headers: forwarded,
      body: ["GET", "HEAD"].includes(request.method)
        ? undefined
        : await request.text(),
      cache: "no-store",
      redirect: "manual",
    });
  } catch {
    return envelope(502, "network_error", "Could not reach the API.");
  }

  // A revoked or expired session: clear the cookie on the way out, so the next
  // page load knows it is signed out rather than retrying with a dead token.
  if (response.status === 401) {
    store.delete(SESSION_COOKIE);
  }

  const body = await response.text();
  return new Response(body || null, {
    status: response.status,
    headers: {
      "content-type": response.headers.get("content-type") ?? "application/json",
      // Never cached: everything behind this is one fleet's operational data,
      // and a shared cache holding it is a cross-tenant leak by another name.
      "cache-control": "no-store",
    },
  });
}

type Context = { params: Promise<{ path: string[] }> };

export async function GET(request: Request, ctx: Context) {
  return proxy(request, (await ctx.params).path);
}
export async function POST(request: Request, ctx: Context) {
  return proxy(request, (await ctx.params).path);
}
export async function PATCH(request: Request, ctx: Context) {
  return proxy(request, (await ctx.params).path);
}
export async function PUT(request: Request, ctx: Context) {
  return proxy(request, (await ctx.params).path);
}
export async function DELETE(request: Request, ctx: Context) {
  return proxy(request, (await ctx.params).path);
}
