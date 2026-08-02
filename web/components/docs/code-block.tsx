"use client";

import { useCallback, useState } from "react";
import { Icon } from "@/components/icons";

/**
 * A code sample on the drench, with a copy button.
 *
 * Highlighting is a single regex pass over the source, not a syntax-highlighting
 * dependency — these samples are curl, JSON and twenty lines of Python, and a
 * parser for each language would cost more bytes than the docs themselves. It
 * builds React nodes rather than an HTML string, so nothing in a sample can ever
 * be interpreted as markup.
 *
 * Four token colours, all verified against --color-field: strings read as
 * signal-bright, keywords and numbers as the amber accent, comments as muted,
 * everything else as plain on-field.
 */

export type Lang =
  | "bash"
  | "json"
  | "python"
  | "javascript"
  | "http"
  | "sql"
  | "text";

const KEYWORDS: Record<Lang, readonly string[]> = {
  python: [
    "import", "from", "def", "return", "if", "else", "elif", "not", "in", "is",
    "class", "for", "while", "with", "as", "raise", "async", "await", "True",
    "False", "None", "try", "except", "pass",
  ],
  javascript: [
    "const", "let", "var", "function", "return", "if", "else", "await", "async",
    "new", "import", "from", "export", "throw", "try", "catch", "true", "false",
    "null", "undefined",
  ],
  bash: ["curl", "export", "echo", "then", "fi", "if"],
  json: ["true", "false", "null"],
  http: ["GET", "POST", "PUT", "DELETE"],
  // SQL samples here are DDL, and written without `--` comments on purpose:
  // the comment group below would have to swallow `--`, which is exactly how a
  // bash sample's long flags are spelled.
  sql: [
    "ALTER", "TABLE", "ADD", "COLUMN", "CREATE", "INDEX", "ON", "WHERE",
    "NOT", "IN", "SELECT", "FROM", "AND", "OR", "NULL", "UNIQUE", "uuid",
    "text",
  ],
  text: [],
};

// Ordered alternation: comments first (they swallow everything to the newline),
// then strings, then numbers, flags and bare words. Each group maps to a class.
const TOKEN =
  /(#[^\n]*|\/\/[^\n]*)|("(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*')|(\b\d+(?:\.\d+)?\b)|(\s--?[A-Za-z][\w-]*)|([A-Za-z_]\w*)/g;

const CLASS = {
  comment: "text-on-field-muted italic",
  string: "text-signal-bright",
  number: "text-code-accent",
  flag: "text-on-field-secondary",
  keyword: "text-code-accent font-semibold",
} as const;

export function highlight(code: string, lang: Lang) {
  const keywords = KEYWORDS[lang];
  const nodes: React.ReactNode[] = [];
  let last = 0;
  let key = 0;

  const push = (text: string, className?: string) => {
    if (!text) return;
    nodes.push(
      className ? (
        <span key={key++} className={className}>
          {text}
        </span>
      ) : (
        text
      ),
    );
  };

  for (const match of code.matchAll(TOKEN)) {
    const [raw, comment, string, number, flag, word] = match;
    const at = match.index ?? 0;
    push(code.slice(last, at));
    last = at + raw.length;

    if (comment) push(raw, CLASS.comment);
    else if (string) push(raw, CLASS.string);
    else if (number) push(raw, CLASS.number);
    else if (flag) push(raw, CLASS.flag);
    else if (word && keywords.includes(word)) push(raw, CLASS.keyword);
    else push(raw);
  }
  push(code.slice(last));
  return nodes;
}

export function CodeBlock({
  code,
  lang = "bash",
  /** Shown in the header bar. Defaults to the language. */
  title,
}: {
  code: string;
  lang?: Lang;
  title?: string;
}) {
  const [copied, setCopied] = useState(false);

  const copy = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard access can be refused (insecure origin, permission). The code
      // is selectable either way, so there is nothing to recover from.
    }
  }, [code]);

  return (
    <div className="not-prose on-field overflow-hidden rounded-card bg-field">
      <div className="flex items-center justify-between gap-4 border-b border-field-line px-4 py-2.5">
        <span className="text-micro font-semibold tracking-[0.02em] text-on-field-secondary">
          {title ?? lang}
        </span>
        <button
          type="button"
          onClick={copy}
          // A live region so the confirmation reaches a screen reader too, not
          // only the eye.
          aria-live="polite"
          className="-mr-1.5 inline-flex items-center gap-1.5 rounded-md px-2 py-1.5 text-micro font-semibold text-on-field-secondary transition-colors duration-150 hover:text-on-field"
        >
          <Icon name={copied ? "check" : "copy"} size={15} strokeWidth={2.2} />
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre className="code-scroll overflow-x-auto px-4 py-4">
        <code className="font-mono text-[0.8125rem] leading-[1.65] text-on-field">
          {highlight(code, lang)}
        </code>
      </pre>
    </div>
  );
}
