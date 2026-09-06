import { describe, expect, it } from "vitest";
import {
  safeNext,
  consoleRedirect,
  CONSOLE_FORGOT_PASSWORD,
  CONSOLE_HOME,
  CONSOLE_LOGIN,
  CONSOLE_RESET_PASSWORD,
  onSessionLost,
} from "@/lib/console-session";

describe("safeNext", () => {
  it("keeps a same-origin path", () => {
    expect(safeNext("/console/jobs/abc")).toBe("/console/jobs/abc");
  });

  it("falls back to the board with nothing to go on", () => {
    expect(safeNext(null)).toBe("/console/board");
    expect(safeNext("")).toBe("/console/board");
  });

  it("refuses a protocol-relative URL", () => {
    // The one that catches people out: a browser reads `//evil.example` as
    // another origin, so honouring it would make the login form an open
    // redirect on the page people are trained to type a password into.
    expect(safeNext("//evil.example/steal")).toBe("/console/board");
  });

  it("refuses an absolute URL", () => {
    expect(safeNext("https://evil.example")).toBe("/console/board");
    expect(safeNext("http://evil.example")).toBe("/console/board");
  });

  it("refuses anything that is not a path", () => {
    expect(safeNext("javascript:alert(1)")).toBe("/console/board");
    expect(safeNext("console/board")).toBe("/console/board");
  });
});

describe("onSessionLost", () => {
  it("replaces with the login page, remembering where you were", () => {
    const seen: string[] = [];
    onSessionLost((href) => seen.push(href), "/console/jobs")();
    expect(seen).toEqual([`${CONSOLE_LOGIN}?next=%2Fconsole%2Fjobs`]);
  });

  it("does not send you back to the login page after signing in", () => {
    const seen: string[] = [];
    onSessionLost((href) => seen.push(href), CONSOLE_LOGIN)();
    expect(seen).toEqual([CONSOLE_LOGIN]);
  });
});

describe("consoleRedirect", () => {
  const out = (path: string, signedIn: boolean) =>
    consoleRedirect(path, { signedIn });

  it("sends a signed-out visitor to the login form", () => {
    expect(out("/console/board/", false)).toBe(CONSOLE_LOGIN);
  });

  it("remembers where a signed-out visitor was headed", () => {
    expect(out("/console/jobs/abc/", false)).toBe(
      `${CONSOLE_LOGIN}?next=%2Fconsole%2Fjobs%2Fabc%2F`,
    );
  });

  it("does not add a next for the place they would land anyway", () => {
    expect(out("/console/", false)).toBe(CONSOLE_LOGIN);
    expect(out("/console/board/", false)).toBe(CONSOLE_LOGIN);
  });

  it("lets a signed-out visitor reach the login form", () => {
    // The regression that matters: `trailingSlash: true` means the real path
    // is `/console/login/`, and a gate comparing it against `/console/login`
    // does not recognise the login page — so it redirects the login page to
    // itself, forever. Both spellings must be let through.
    expect(out("/console/login/", false)).toBeNull();
    expect(out("/console/login", false)).toBeNull();
  });

  it("keeps a signed-in dispatcher off the login form", () => {
    expect(out("/console/login/", true)).toBe(CONSOLE_HOME);
  });

  it("lets a signed-in dispatcher through to anything else", () => {
    expect(out("/console/board/", true)).toBeNull();
    expect(out("/console/jobs/abc/", true)).toBeNull();
  });

  it("hands safeNext something safeNext accepts", () => {
    // The two ends of one journey: whatever the gate puts in the URL has to
    // survive being read back, or signing in silently drops people on the
    // board instead of where they asked for.
    const redirect = out("/console/jobs/abc/", false)!;
    const next = new URL(redirect, "http://acme.test").searchParams.get("next");
    expect(safeNext(next)).toBe("/console/jobs/abc/");
  });

  it("lets a signed-out visitor reach the forgot-password form", () => {
    expect(out(CONSOLE_FORGOT_PASSWORD, false)).toBeNull();
    expect(out(`${CONSOLE_FORGOT_PASSWORD}/`, false)).toBeNull();
  });

  it("keeps a signed-in dispatcher off the forgot-password form", () => {
    // They already have a working session; the form has nothing for them.
    expect(out(CONSOLE_FORGOT_PASSWORD, true)).toBe(CONSOLE_HOME);
  });

  it("lets a signed-out visitor reach the reset-password form", () => {
    expect(out(CONSOLE_RESET_PASSWORD, false)).toBeNull();
  });

  it("lets a signed-in visitor reach the reset-password form too", () => {
    // Unlike login and forgot-password: the link was mailed for a reason,
    // and a session already sitting in this browser is not necessarily for
    // the account the link names — see the constant's own comment.
    expect(out(CONSOLE_RESET_PASSWORD, true)).toBeNull();
  });
});
