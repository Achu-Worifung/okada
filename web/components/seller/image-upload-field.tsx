"use client";

import { useRef, useState } from "react";
import { Notice, QuietButton } from "@/components/developers/ui";
import { ApiError } from "@/lib/seller-api";

/**
 * A single-image uploader: shows the current image (or a placeholder), and a
 * button that picks a file and PUTs it. The parent owns the upload call
 * (`onUpload`) and the resulting entity, so this widget is reused for the store
 * logo, the store banner and item photos alike.
 *
 * A cache-busting query is appended to the preview after an upload so the new
 * image shows immediately even though the serve URL is stable.
 */
export function ImageUploadField({
  label,
  hint,
  currentUrl,
  aspect = "square",
  onUpload,
  onAuthError,
}: {
  label: string;
  hint?: string;
  currentUrl: string | null;
  aspect?: "square" | "wide";
  onUpload: (file: File) => Promise<void>;
  onAuthError: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cacheBust, setCacheBust] = useState(0);

  const previewUrl =
    currentUrl === null
      ? null
      : cacheBust === 0
        ? currentUrl
        : `${currentUrl}?v=${cacheBust}`;

  async function pick(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ""; // allow re-picking the same file
    if (!file) return;
    setError(null);
    setBusy(true);
    try {
      await onUpload(file);
      setCacheBust(Date.now());
    } catch (caught) {
      if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
      else
        setError(
          caught instanceof ApiError
            ? caught.message
            : "Couldn't upload that image. Try a JPG, PNG or WebP.",
        );
    } finally {
      setBusy(false);
    }
  }

  const wide = aspect === "wide";
  const box = wide ? "h-24 w-full" : "h-20 w-20";

  return (
    <div>
      <label className="block text-small font-bold tracking-[-0.01em] text-ink">
        {label}
      </label>
      <div
        className={`mt-2 flex gap-4 ${
          wide ? "flex-col items-start" : "items-center"
        }`}
      >
        <div
          className={`${box} shrink-0 overflow-hidden rounded-field border border-border bg-bg-softer`}
        >
          {previewUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={previewUrl}
              alt={`${label} preview`}
              className="h-full w-full object-cover"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center text-micro text-muted">
              None
            </div>
          )}
        </div>
        <div>
          <input
            ref={inputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            onChange={pick}
            className="hidden"
          />
          <QuietButton busy={busy} onClick={() => inputRef.current?.click()}>
            {previewUrl ? "Replace" : "Upload"}
          </QuietButton>
        </div>
      </div>
      {hint && <p className="mt-1.5 text-micro text-muted">{hint}</p>}
      {error && (
        <div className="mt-2">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
    </div>
  );
}
