import type { Metadata } from "next";
import { CodeBlock } from "@/components/docs/code-block";
import { DocsShell } from "@/components/docs/docs-shell";
import { Callout, RefTable } from "@/components/docs/primitives";
import { errors } from "@/content/developers";

export const metadata: Metadata = {
  title: "Errors",
  description:
    "The OkadaDrop API error envelope, every code it returns, and which failures are worth retrying.",
  alternates: { canonical: "/developers/errors" },
};

const ENVELOPE = `{
  "error": {
    "code": "not_found",
    "message": "Delivery not found.",
    "details": {}
  }
}`;

const VALIDATION = `{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "details": {
      "errors": [
        {
          "loc": ["body", "recipient_phone"],
          "msg": "Field required",
          "type": "missing"
        }
      ]
    }
  }
}`;

export default function ErrorsPage() {
  return (
    <DocsShell
      current="/developers/errors"
      title={errors.title}
      intro={errors.intro}
    >
      <h2>The envelope</h2>
      <p>
        Every failure, from every endpoint, has this shape. There is no other
        error format to handle.
      </p>
      <CodeBlock code={ENVELOPE} lang="json" title="Any error" />

      <h2>Codes</h2>
      <RefTable
        caption="HTTP statuses, error codes and what they mean"
        columns={[
          { key: "status", header: "Status", mono: true },
          { key: "code", header: "Code", mono: true },
          { key: "meaning", header: "Meaning" },
        ]}
        rows={errors.codes.map((row) => ({
          status: row.status,
          code: row.code,
          meaning: row.meaning,
        }))}
      />

      <h2>Validation errors</h2>
      <p>
        A <code>422</code> names every field that failed, so you can surface the
        problem rather than a generic failure.
      </p>
      <CodeBlock code={VALIDATION} lang="json" title="422 response" />

      <h2>Retrying</h2>
      <p>{errors.retryAdvice}</p>

      <Callout title="Booking is not idempotent">
        There is no idempotency key today. If a <code>POST /partner/deliveries</code>{" "}
        times out, do not blind-retry it — you may book the same parcel twice.
        List your recent deliveries first and check whether the first attempt
        landed.
      </Callout>
    </DocsShell>
  );
}
