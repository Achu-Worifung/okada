"use client";

import { useCallback, useId, useState } from "react";
import { Icon } from "@/components/icons";
import { highlight, type Lang } from "@/components/docs/code-block";

/**
 * The same code sample in more than one language, behind a tab bar.
 *
 * Partner integrations aren't written in curl — they're written in a server
 * language calling the API over HTTP. So every request example here is offered
 * in the languages people actually reach for: curl to try it from a terminal,
 * then JavaScript and Python for the code that ships. We deliberately skip
 * PowerShell — a `curl` line already runs in it, and a real PowerShell sample
 * would be `Invoke-RestMethod` noise nobody on this API is asking for.
 *
 * Highlighting, colours and the copy button are shared with CodeBlock; this
 * only adds the tab strip and remembers which tab you're on.
 */

export type CodeSample = {
  /** Tab label and header title, e.g. "curl", "JavaScript", "Python". */
  label: string;
  lang: Lang;
  code: string;
};

export function CodeTabs({ samples }: { samples: readonly CodeSample[] }) {
  const [active, setActive] = useState(0);
  const [copied, setCopied] = useState(false);
  const groupId = useId();
  const current = samples[active];

  const copy = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(current.code);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // The code is selectable either way — see CodeBlock.
    }
  }, [current.code]);

  return (
    <div className="not-prose on-field overflow-hidden rounded-card bg-field">
      <div className="flex items-center justify-between gap-4 border-b border-field-line pr-4">
        <div
          role="tablist"
          aria-label="Choose a language"
          // scroll-rail: the selected tab's underline sits a pixel below the
          // strip, and `overflow-x` makes the vertical axis scrollable too, so
          // without this the browser hangs a scrollbar in the tab bar over one
          // pixel of underline.
          className="scroll-rail flex min-w-0 overflow-x-auto"
        >
          {samples.map((sample, i) => {
            const selected = i === active;
            return (
              <button
                key={sample.label}
                type="button"
                role="tab"
                id={`${groupId}-tab-${i}`}
                aria-selected={selected}
                aria-controls={`${groupId}-panel`}
                onClick={() => {
                  setActive(i);
                  setCopied(false);
                }}
                className={`relative whitespace-nowrap px-4 py-2.5 text-micro font-semibold tracking-[0.02em] transition-colors duration-150 ${
                  selected
                    ? "text-on-field after:absolute after:inset-x-3 after:-bottom-px after:h-0.5 after:rounded-full after:bg-signal-bright"
                    : "text-on-field-muted hover:text-on-field-secondary"
                }`}
              >
                {sample.label}
              </button>
            );
          })}
        </div>
        <button
          type="button"
          onClick={copy}
          aria-live="polite"
          className="-mr-1.5 inline-flex flex-none items-center gap-1.5 rounded-md px-2 py-1.5 text-micro font-semibold text-on-field-secondary transition-colors duration-150 hover:text-on-field"
        >
          <Icon name={copied ? "check" : "copy"} size={15} strokeWidth={2.2} />
          {copied ? "Copied" : "Copy"}
        </button>
      </div>
      <pre
        id={`${groupId}-panel`}
        role="tabpanel"
        aria-labelledby={`${groupId}-tab-${active}`}
        className="code-scroll overflow-x-auto px-4 py-4"
      >
        <code className="font-mono text-[0.8125rem] leading-[1.65] text-on-field">
          {highlight(current.code, current.lang)}
        </code>
      </pre>
    </div>
  );
}
