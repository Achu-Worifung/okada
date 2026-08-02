import type { Metadata } from "next";
import { CodeBlock } from "@/components/docs/code-block";
import { CodeTabs } from "@/components/docs/code-tabs";
import { DocsShell } from "@/components/docs/docs-shell";
import { Callout, RefTable } from "@/components/docs/primitives";
import { authentication, developers } from "@/content/developers";

export const metadata: Metadata = {
  title: "Authentication",
  description:
    "How OkadaDrop Partner API keys work: sending them, storing them, rotating them, and the per-key rate limit.",
  alternates: { canonical: "/developers/authentication" },
};

const HEADER = `Authorization: Bearer sk_live_a1b2c3d4e5f6g7h8i9j0
Content-Type: application/json`;

const CURL = `curl ${developers.apiBase}/partner/deliveries \\
  -H "Authorization: Bearer $SOMA_API_KEY"`;

const AUTH_JS = `const res = await fetch("${developers.apiBase}/partner/deliveries", {
  headers: { Authorization: \`Bearer \${process.env.SOMA_API_KEY}\` },
});`;

const AUTH_PY = `import os
import requests

res = requests.get(
    "${developers.apiBase}/partner/deliveries",
    headers={"Authorization": f"Bearer {os.environ['SOMA_API_KEY']}"},
)`;

const LIMITED = `HTTP/1.1 429 Too Many Requests
Retry-After: 60

{
  "error": {
    "code": "http_error",
    "message": "API rate limit exceeded. Please slow down.",
    "details": {}
  }
}`;

export default function AuthenticationPage() {
  return (
    <DocsShell
      current="/developers/authentication"
      title={authentication.title}
      intro={authentication.intro}
    >
      <h2>{authentication.sections[0].heading}</h2>
      <p>{authentication.sections[0].body}</p>
      <CodeBlock code={HEADER} lang="http" title="Request headers" />
      <CodeTabs
        samples={[
          { label: "curl", lang: "bash", code: CURL },
          { label: "JavaScript", lang: "javascript", code: AUTH_JS },
          { label: "Python", lang: "python", code: AUTH_PY },
        ]}
      />

      <h2>Anatomy of a key</h2>
      <RefTable
        caption="The parts of a OkadaDrop API key"
        columns={[
          { key: "part", header: "Part", mono: true },
          { key: "meaning", header: "What it is" },
        ]}
        rows={authentication.keyAnatomy.map((row) => ({
          part: row.part,
          meaning: row.meaning,
        }))}
      />

      {authentication.sections.slice(1).map((section) => (
        <div key={section.heading}>
          <h2>{section.heading}</h2>
          <p>{section.body}</p>
        </div>
      ))}

      <Callout tone="warn" title="A key is shown exactly once">
        OkadaDrop stores only a SHA-256 hash of your key. Nobody at OkadaDrop can read it
        back to you — not support, not an engineer with database access. If you
        lose it, revoke it from the dashboard and mint a new one.
      </Callout>

      <h2>{authentication.rateLimit.heading}</h2>
      <p>{authentication.rateLimit.body}</p>
      <CodeBlock code={LIMITED} lang="json" title="429 response" />

      <h2>Test and live</h2>
      <p>
        There is one environment today, and keys are prefixed{" "}
        <code>sk_live_</code> accordingly: a delivery you book is a real delivery
        that a real rider will come and collect. Point a second key at your
        staging deployment of OkadaDrop if you need a sandbox — mint one labelled{" "}
        <code>Staging</code> so the two are never confused in your dashboard.
      </p>
    </DocsShell>
  );
}
