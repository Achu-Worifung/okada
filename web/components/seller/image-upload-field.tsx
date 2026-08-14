"use client";

import { useId, useRef, useState } from "react";
import { Notice, QuietButton } from "@/components/developers/ui";
import { ApiError } from "@/lib/seller-api";

/** The server's own cap (`settings.max_upload_bytes`). Checked here too so a
 *  seller on a slow connection isn't made to upload 12 MB before being told. */
const MAX_BYTES = 10 * 1024 * 1024;
const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

/**
 * A single-image uploader: shows the current image (or an empty state that says
 * where the image will appear), and the controls to put one there, swap it, or
 * take it down. The parent owns the calls (`onUpload` / `onRemove`) and the
 * resulting entity, so this widget is reused for the store logo, the store
 * banner and item photos alike.
 *
 * Two things it is careful about, because this section commits differently from
 * the form it sits under:
 *
 *  - **It says what happened.** Picking a file writes to the server there and
 *    then — there is no Save to press afterwards — so the upload confirms in
 *    words rather than leaving the seller to infer it from a changed preview.
 *  - **It can be undone.** Without a remove, "Replace" was the only way out of
 *    a wrong photo, which is not a way out at all if you have no better one to
 *    hand. Removing asks first: it is the one destructive control here.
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
  onRemove,
  onAuthError,
}: {
  label: string;
  hint?: string;
  currentUrl: string | null;
  aspect?: "square" | "wide";
  onUpload: (file: File) => Promise<void>;
  /** Omit to ship without a remove — item photos have no endpoint for it. */
  onRemove?: () => Promise<void>;
  onAuthError: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const titleId = useId();
  const [busy, setBusy] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [cacheBust, setCacheBust] = useState(0);

  const previewUrl =
    currentUrl === null
      ? null
      : cacheBust === 0
        ? currentUrl
        : `${currentUrl}?v=${cacheBust}`;

  /** "Logo" -> "logo", so every control here says which image it acts on.
   *  Two buttons both announcing "Upload" is what a screen reader used to find
   *  on this section, which is indistinguishable from one button twice. */
  const noun = label.toLowerCase();

  function fail(caught: unknown, fallback: string) {
    if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
    else setError(caught instanceof ApiError ? caught.message : fallback);
  }

  async function pick(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = ""; // allow re-picking the same file
    if (!file) return;
    setError(null);
    setNotice(null);

    if (!ACCEPTED.includes(file.type)) {
      setError(`That file is a ${file.type || "kind we can't read"}. Pick a JPG, PNG or WebP.`);
      return;
    }
    if (file.size > MAX_BYTES) {
      setError(
        `That image is ${(file.size / 1024 / 1024).toFixed(1)} MB — keep it under 10 MB.`,
      );
      return;
    }

    setBusy(true);
    try {
      await onUpload(file);
      setCacheBust(Date.now());
      setNotice(
        previewUrl ? `New ${noun} saved.` : `${label} saved. It's live on your store.`,
      );
    } catch (caught) {
      fail(caught, "Couldn't upload that image. Try a JPG, PNG or WebP.");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    if (!onRemove) return;
    setError(null);
    setNotice(null);
    setRemoving(true);
    try {
      await onRemove();
      setConfirming(false);
      setNotice(`${label} removed.`);
    } catch (caught) {
      fail(caught, `Couldn't remove the ${noun}. Try again.`);
    } finally {
      setRemoving(false);
    }
  }

  const wide = aspect === "wide";
  const box = wide ? "h-28 w-full" : "h-20 w-20";

  return (
    // A group rather than a stray <label>: the title names a section of
    // controls, not a form field, and a <label> pointing at nothing is a
    // label a screen reader can never resolve.
    <div role="group" aria-labelledby={titleId}>
      <p
        id={titleId}
        className="block text-small font-bold tracking-[-0.01em] text-ink"
      >
        {label}
      </p>
      <div
        className={`mt-2 flex gap-4 ${wide ? "flex-col items-start" : "items-center"}`}
      >
        <div
          className={`${box} shrink-0 overflow-hidden rounded-field border border-border bg-softer`}
        >
          {previewUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={previewUrl}
              alt={`Your store's ${noun}`}
              className="h-full w-full object-cover"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center px-3 text-center text-micro text-muted">
              {wide ? "No cover image yet" : "No logo"}
            </div>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPTED.join(",")}
            onChange={pick}
            className="hidden"
          />
          <QuietButton
            busy={busy}
            disabled={removing || confirming}
            onClick={() => inputRef.current?.click()}
          >
            {previewUrl ? `Replace ${noun}` : `Upload ${noun}`}
          </QuietButton>

          {onRemove && previewUrl && !confirming && (
            <QuietButton
              tone="danger"
              disabled={busy}
              onClick={() => {
                setNotice(null);
                setError(null);
                setConfirming(true);
              }}
            >
              Remove
            </QuietButton>
          )}
          {onRemove && previewUrl && confirming && (
            <>
              <span className="text-micro text-secondary">
                Take the {noun} off your store?
              </span>
              <QuietButton tone="danger" busy={removing} onClick={remove}>
                Yes, remove it
              </QuietButton>
              <QuietButton
                disabled={removing}
                onClick={() => setConfirming(false)}
              >
                Keep it
              </QuietButton>
            </>
          )}
        </div>
      </div>
      {hint && <p className="mt-1.5 text-micro text-muted">{hint}</p>}
      {notice && (
        <div className="mt-2">
          <Notice tone="success">{notice}</Notice>
        </div>
      )}
      {error && (
        <div className="mt-2">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
    </div>
  );
}
