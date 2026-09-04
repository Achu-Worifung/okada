import { readFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { MAX_ROWS, parseJobs, splitRows, templateCsv } from "@/lib/csv/jobs";

/** Shared with backend/tests/test_csv_import_agreement.py — see its README. */
const FIXTURES = join(__dirname, "../../../fixtures/csv");
const expected: Record<
  string,
  { ok: boolean; rows?: number; row?: number; field?: string }
> = JSON.parse(readFileSync(join(FIXTURES, "expected.json"), "utf8"));

const fixture = (name: string) => readFileSync(join(FIXTURES, name), "utf8");

describe("splitRows", () => {
  it("keeps a comma inside a quoted field", () => {
    expect(splitRows('a,"b,c",d')).toEqual([["a", "b,c", "d"]]);
  });

  it("reads a doubled quote as one quote", () => {
    expect(splitRows('a,"say ""hi""",c')).toEqual([["a", 'say "hi"', "c"]]);
  });

  it("keeps a newline inside a quoted field", () => {
    expect(splitRows('a,"one\ntwo",c')).toEqual([["a", "one\ntwo", "c"]]);
  });

  it("treats CRLF as one break", () => {
    expect(splitRows("a,b\r\nc,d")).toEqual([
      ["a", "b"],
      ["c", "d"],
    ]);
  });

  it("strips a byte-order mark", () => {
    // Excel writes one, and "\uFEFFpickup_address" is not "pickup_address" —
    // so without this every file exported from Excel is missing its first
    // required column, and the whole import is refused for a reason the
    // dispatcher cannot see in their own spreadsheet.
    expect(splitRows("\uFEFFpickup_address,x")).toEqual([
      ["pickup_address", "x"],
    ]);
  });
});

describe("parseJobs — the shared fixtures", () => {
  const names = readdirSync(FIXTURES).filter((name) => name.endsWith(".csv"));

  it("covers every fixture", () => {
    // Otherwise adding a fixture for the backend silently leaves this side
    // untested, which is the exact drift these fixtures exist to prevent.
    expect(names.sort()).toEqual(Object.keys(expected).sort());
  });

  for (const name of names) {
    it(`agrees on ${name}`, () => {
      const want = expected[name];
      const result = parseJobs(fixture(name));
      expect(result.ok).toBe(want.ok);
      if (result.ok) {
        expect(result.rows).toHaveLength(want.rows!);
      } else {
        expect(result.errors.some((e) => e.row === want.row)).toBe(true);
        expect(result.errors.some((e) => e.field === want.field)).toBe(true);
      }
    });
  }
});

describe("parseJobs", () => {
  it("numbers rows the way a spreadsheet does", () => {
    // The header is row 1, so the first data row is 2 — the number the
    // dispatcher can click on in their own file. Off by one here and every
    // error points at the wrong line.
    const result = parseJobs(fixture("bad-coordinate.csv"));
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors[0].row).toBe(3);
  });

  it("reports a missing column before reading any row", () => {
    const result = parseJobs(fixture("bad-missing-column.csv"));
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.errors.every((e) => e.row === 1)).toBe(true);
    }
  });

  it("reports every bad row at once", () => {
    // One error per upload turns a ten-mistake file into ten upload cycles,
    // which is how a fleet decides the feature does not work.
    const header = fixture("good-minimal.csv").split("\n")[0];
    const bad = "a,x,y,b,1,2,Someone,+2332000";
    const result = parseJobs(`${header}\n${bad}\n${bad}\n`);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(new Set(result.errors.map((e) => e.row))).toEqual(new Set([2, 3]));
    }
  });

  it("ignores a trailing blank line", () => {
    // Every spreadsheet export has one, and refusing the file over it would
    // be refusing every file.
    const result = parseJobs(`${fixture("good-minimal.csv")}\n\n`);
    expect(result.ok).toBe(true);
    if (result.ok) expect(result.rows).toHaveLength(1);
  });

  it("refuses an empty file", () => {
    expect(parseJobs("").ok).toBe(false);
  });

  it("refuses a header with no rows under it", () => {
    const header = fixture("good-minimal.csv").split("\n")[0];
    const result = parseJobs(`${header}\n`);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors[0].message).toMatch(/no jobs/);
  });

  it(`refuses more than ${MAX_ROWS} jobs`, () => {
    const lines = fixture("good-minimal.csv").trim().split("\n");
    const many = [lines[0], ...Array(MAX_ROWS + 1).fill(lines[1])].join("\n");
    const result = parseJobs(many);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors[0].message).toMatch(/at most 500/);
  });

  it("defaults the optional columns", () => {
    const result = parseJobs(fixture("good-minimal.csv"));
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.rows[0].package_size).toBe("small");
      expect(result.rows[0].verification_method).toBe("none");
      expect(result.rows[0].package_description).toBeNull();
    }
  });

  it("reads the quoted fields in the full fixture", () => {
    const result = parseJobs(fixture("good-full.csv"));
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.rows[0].pickup_address).toBe("Osu, Oxford Street");
      expect(result.rows[0].package_description).toBe("Two boxes, fragile");
      expect(result.rows[0].verification_method).toBe("otp");
    }
  });
});

describe("templateCsv", () => {
  it("is a file the parser would accept the header of", () => {
    const result = parseJobs(templateCsv());
    // No rows, but no *column* complaints either — which is the only thing a
    // template can get wrong.
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.errors[0].message).toMatch(/no jobs/);
  });
});
