import { describe, expect, it } from "vitest";
import { isUnder, samePath, trimSlash } from "@/lib/paths";

describe("trimSlash", () => {
  it("drops a trailing slash", () => {
    expect(trimSlash("/console/board/")).toBe("/console/board");
  });
  it("leaves a path that has none", () => {
    expect(trimSlash("/console/board")).toBe("/console/board");
  });
  it("leaves the root alone", () => {
    expect(trimSlash("/")).toBe("/");
  });
});

describe("samePath", () => {
  it("matches across the trailing slash, in both directions", () => {
    expect(samePath("/console/board/", "/console/board")).toBe(true);
    expect(samePath("/console/board", "/console/board/")).toBe(true);
  });
  it("does not match different pages", () => {
    expect(samePath("/console/board/", "/console/jobs/")).toBe(false);
  });
});

describe("isUnder", () => {
  it("matches the prefix itself and its children", () => {
    expect(isUnder("/console/jobs/", "/console/jobs")).toBe(true);
    expect(isUnder("/console/jobs/abc/", "/console/jobs")).toBe(true);
  });
  it("does not match a sibling that merely starts the same", () => {
    // The reason this is not `startsWith`: a nav built on it would light up
    // "Jobs" on a page that has nothing to do with jobs.
    expect(isUnder("/console/jobsearch/", "/console/jobs")).toBe(false);
  });
  it("does not match a parent", () => {
    expect(isUnder("/console/", "/console/jobs")).toBe(false);
  });
});
