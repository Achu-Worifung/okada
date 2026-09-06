/**
 * Where the Next server finds the API.
 *
 * Distinct from `NEXT_PUBLIC_API_BASE_URL`, which is baked into the browser
 * bundle for the public tracking page. This one is read at runtime and may be
 * a cluster-internal address, so proxied console traffic never leaves the VPC.
 */
export const API_BASE_URL =
  process.env.API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_BASE_URL ??
  "http://localhost:8000/api/v1";

/** The backend's error envelope, which the proxy passes through untouched. */
export type ErrorEnvelope = { error?: { code?: string; message?: string } };

/**
 * A JSON response mirroring the backend's envelope, for failures the proxy
 * itself produces (an unreachable API, a missing session). Every caller in the
 * repo pattern-matches on this shape, so the proxy inventing a second one
 * would mean two error paths for one kind of failure.
 */
export function envelope(
  status: number,
  code: string,
  message: string,
): Response {
  return Response.json({ error: { code, message } }, { status });
}
