/**
 * Reading a dispatcher's spreadsheet, in the browser, before anything is sent.
 *
 * A Ghanaian fleet's dispatch today is a WhatsApp list or a spreadsheet
 * somebody retypes into a phone. Meeting that is worth more than the Partner
 * API, because the fleets who need this most are the ones with nobody to write
 * an integration.
 *
 * The backend already refuses a whole file on one bad row and names the row
 * (`app/modules/fleet/csv_import.py`). This is not a substitute for that — it
 * is what makes a 200-row import a reasonable thing to ask somebody to
 * confirm: they see every problem at once, fix them, and press the button
 * knowing what will happen. Validating twice is the point, not duplication.
 *
 * **It must agree with the backend about what a valid row is.** A client that
 * accepts what the server rejects turns the preview into a lie, and one that
 * rejects what the server accepts is a feature that mysteriously does not
 * work. Every rule below mirrors a named constant or check there, and a test
 * asserts the two agree on a shared fixture.
 */

/** Mirrors REQUIRED_COLUMNS in app/modules/fleet/csv_import.py. */
export const REQUIRED_COLUMNS = [
  "pickup_address",
  "pickup_lat",
  "pickup_lng",
  "dropoff_address",
  "dropoff_lat",
  "dropoff_lng",
  "recipient_name",
  "recipient_phone",
] as const;

/** Mirrors OPTIONAL_COLUMNS. Anything else in the header is ignored. */
export const OPTIONAL_COLUMNS = [
  "package_size",
  "package_description",
  "verification_method",
] as const;

/** Mirrors MAX_ROWS. One import is a dispatcher's morning, not a migration. */
export const MAX_ROWS = 500;

/** Mirrors PackageSize / VerificationMethod in app/modules/enums.py. */
const PACKAGE_SIZES = ["small", "medium", "large"] as const;
const VERIFICATION_METHODS = ["none", "otp", "signature", "photo"] as const;

export type JobRow = {
  pickup_address: string;
  pickup_lat: number;
  pickup_lng: number;
  dropoff_address: string;
  dropoff_lat: number;
  dropoff_lng: number;
  recipient_name: string;
  recipient_phone: string;
  package_size: string;
  package_description: string | null;
  verification_method: string;
};

export type RowError = {
  /**
   * Counted the way a spreadsheet counts, so the header is row 1 and this is
   * the number the dispatcher can actually click on in their own file.
   */
  row: number;
  field: string | null;
  message: string;
};

export type ParseResult =
  | { ok: true; rows: JobRow[] }
  | { ok: false; errors: RowError[] };

/* --------------------------------------------------------------- reading --- */

/**
 * Split CSV text into rows of cells.
 *
 * Hand-written rather than a dependency: the console has three runtime
 * dependencies and this is thirty lines. It handles the two things a real
 * export from Excel or Sheets actually does — quoted fields containing commas
 * or newlines, and `""` as an escaped quote — and nothing more exotic, which
 * is the same subset Python's `csv` module reads by default on the other side.
 */
export function splitRows(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let quoted = false;

  // A byte-order mark from Excel would otherwise become part of the first
  // header name, and "\uFEFFpickup_address" is not "pickup_address". Written
  // as an escape rather than the character itself: an invisible byte in source
  // is a byte nobody can review.
  const input = text.replace(/^\uFEFF/, "");

  for (let i = 0; i < input.length; i += 1) {
    const char = input[i];
    if (quoted) {
      if (char !== '"') {
        cell += char;
      } else if (input[i + 1] === '"') {
        cell += '"';
        i += 1;
      } else {
        quoted = false;
      }
      continue;
    }
    if (char === '"') {
      quoted = true;
    } else if (char === ",") {
      row.push(cell);
      cell = "";
    } else if (char === "\n" || char === "\r") {
      // \r\n is one break, not two.
      if (char === "\r" && input[i + 1] === "\n") i += 1;
      row.push(cell);
      rows.push(row);
      row = [];
      cell = "";
    } else {
      cell += char;
    }
  }
  if (cell !== "" || row.length > 0) {
    row.push(cell);
    rows.push(row);
  }
  return rows;
}

/* ------------------------------------------------------------ validating --- */

export function parseJobs(text: string): ParseResult {
  const rows = splitRows(text);
  if (rows.length === 0) {
    return { ok: false, errors: [{ row: 1, field: null, message: "The file is empty." }] };
  }

  // Mirrors the backend's header normalisation: trimmed and lower-cased.
  const header = rows[0].map((name) => name.trim().toLowerCase());
  const missing = REQUIRED_COLUMNS.filter((column) => !header.includes(column));
  if (missing.length > 0) {
    // Reported before a single row is read, because a missing column is a
    // problem with the file rather than with anything in it — and listing 200
    // identical row errors would bury that.
    return {
      ok: false,
      errors: missing.map((column) => ({
        row: 1,
        field: column,
        message: `The file has no '${column}' column.`,
      })),
    };
  }

  const jobs: JobRow[] = [];
  const errors: RowError[] = [];

  for (let i = 1; i < rows.length; i += 1) {
    const spreadsheetRow = i + 1; // row 1 is the header
    const values = toRecord(header, rows[i]);
    // A trailing blank line is not a mistake — every spreadsheet export has one.
    if (Object.values(values).every((value) => value === "")) continue;

    if (jobs.length + errors.length >= MAX_ROWS) {
      errors.push({
        row: spreadsheetRow,
        field: null,
        message: `Import at most ${MAX_ROWS} jobs at a time.`,
      });
      break;
    }

    const before = errors.length;
    const job = toJob(values, spreadsheetRow, errors);
    if (errors.length === before && job) jobs.push(job);
  }

  if (errors.length > 0) return { ok: false, errors };
  if (jobs.length === 0) {
    return {
      ok: false,
      errors: [{ row: 1, field: null, message: "The file has no jobs in it." }],
    };
  }
  return { ok: true, rows: jobs };
}

function toRecord(header: string[], cells: string[]): Record<string, string> {
  const values: Record<string, string> = {};
  header.forEach((name, index) => {
    values[name] = (cells[index] ?? "").trim();
  });
  return values;
}

function toJob(
  values: Record<string, string>,
  row: number,
  errors: RowError[],
): JobRow | null {
  const text = (field: string, max: number): string => {
    const value = values[field] ?? "";
    if (!value) {
      errors.push({ row, field, message: `${label(field)} is required.` });
    } else if (value.length > max) {
      errors.push({
        row,
        field,
        message: `${label(field)} is longer than ${max} characters.`,
      });
    }
    return value;
  };

  const coordinate = (field: string, limit: number): number => {
    const raw = values[field] ?? "";
    const value = Number(raw);
    if (raw === "" || Number.isNaN(value)) {
      errors.push({
        row,
        field,
        // The backend's wording, so a dispatcher who somehow sees both is not
        // reading two different explanations of one mistake.
        message: `'${raw}' is not a coordinate — ${field} needs a number like 5.6037.`,
      });
      return 0;
    }
    if (value < -limit || value > limit) {
      errors.push({
        row,
        field,
        message: `${value} is outside the possible range for ${field}.`,
      });
    }
    return value;
  };

  const choice = (
    field: string,
    allowed: readonly string[],
    fallback: string,
  ): string => {
    const raw = (values[field] ?? "").toLowerCase();
    if (!raw) return fallback;
    if (!allowed.includes(raw)) {
      errors.push({
        row,
        field,
        message: `'${values[field]}' is not a valid ${field} — use one of: ${allowed.join(", ")}.`,
      });
      return fallback;
    }
    return raw;
  };

  return {
    pickup_address: text("pickup_address", 255),
    pickup_lat: coordinate("pickup_lat", 90),
    pickup_lng: coordinate("pickup_lng", 180),
    dropoff_address: text("dropoff_address", 255),
    dropoff_lat: coordinate("dropoff_lat", 90),
    dropoff_lng: coordinate("dropoff_lng", 180),
    recipient_name: text("recipient_name", 120),
    recipient_phone: text("recipient_phone", 20),
    package_size: choice("package_size", PACKAGE_SIZES, "small"),
    package_description: values.package_description || null,
    verification_method: choice(
      "verification_method",
      VERIFICATION_METHODS,
      "none",
    ),
  };
}

function label(field: string): string {
  const words = field.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** The header a fleet can download and fill in. */
export function templateCsv(): string {
  return `${[...REQUIRED_COLUMNS, ...OPTIONAL_COLUMNS].join(",")}\n`;
}
