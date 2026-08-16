"use client";

import { useState } from "react";
import { Button, Field, Notice } from "@/components/developers/ui";
import { ApiError, sellerApi, type Seller } from "@/lib/seller-api";

/**
 * The seller's own account: change the email and SMS number an order alert goes
 * to, and change the password. Separate from the store profile — this is who the
 * seller *is*, not what they sell.
 */
export function ProfilePanel({
  token,
  seller,
  onChanged,
  onAuthError,
}: {
  token: string;
  seller: Seller;
  onChanged: (seller: Seller) => void;
  onAuthError: () => void;
}) {
  const [email, setEmail] = useState(seller.email);
  const [phone, setPhone] = useState(seller.phone ?? "");
  const [savingContact, setSavingContact] = useState(false);
  const [contactError, setContactError] = useState<string | null>(null);
  const [contactNotice, setContactNotice] = useState<string | null>(null);

  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [savingPw, setSavingPw] = useState(false);
  const [pwError, setPwError] = useState<string | null>(null);
  const [pwNotice, setPwNotice] = useState<string | null>(null);

  function handle(caught: unknown, set: (m: string) => void, fallback: string) {
    if (caught instanceof ApiError && caught.isUnauthorized) onAuthError();
    else set(caught instanceof ApiError ? caught.message : fallback);
  }

  const contactDirty =
    email.trim() !== seller.email || phone.trim() !== (seller.phone ?? "");

  async function saveContact(event: React.FormEvent) {
    event.preventDefault();
    setContactError(null);
    setContactNotice(null);
    setSavingContact(true);
    try {
      const updated = await sellerApi.updateProfile(token, {
        email: email.trim(),
        phone: phone.trim() === "" ? null : phone.trim(),
      });
      onChanged(updated);
      setContactNotice("Saved. Order alerts go here now.");
    } catch (caught) {
      handle(caught, setContactError, "Couldn't save your details. Try again.");
    } finally {
      setSavingContact(false);
    }
  }

  async function savePassword(event: React.FormEvent) {
    event.preventDefault();
    setPwError(null);
    setPwNotice(null);
    if (next.length < 10) {
      setPwError("Use at least 10 characters for the new password.");
      return;
    }
    setSavingPw(true);
    try {
      await sellerApi.changePassword(token, {
        current_password: current,
        new_password: next,
      });
      setCurrent("");
      setNext("");
      setPwNotice("Password changed.");
    } catch (caught) {
      handle(caught, setPwError, "Couldn't change your password.");
    } finally {
      setSavingPw(false);
    }
  }

  return (
    <div className="flex flex-col gap-10">
      <form onSubmit={saveContact} className="flex flex-col gap-5">
        <div>
          <h2 className="text-heading text-ink">Contact & alerts</h2>
          <p className="mt-1.5 text-small text-secondary">
            We email — and, if you add a number, text — you when an order comes in.
          </p>
        </div>
        <Field label="Email" value={email} onChange={setEmail} required maxLength={255} />
        <Field
          label="Phone (for SMS alerts)"
          value={phone}
          onChange={setPhone}
          maxLength={20}
          hint="Optional. Include the country code, e.g. +233…"
        />
        {contactError && <Notice tone="error">{contactError}</Notice>}
        {contactNotice && <Notice tone="success">{contactNotice}</Notice>}
        <div className="border-t border-divider pt-5">
          <Button type="submit" busy={savingContact} disabled={!contactDirty}>
            {contactDirty ? "Save changes" : "Saved"}
          </Button>
        </div>
      </form>

      <form onSubmit={savePassword} className="flex flex-col gap-5">
        <h2 className="text-heading text-ink">Password</h2>
        <Field
          label="Current password"
          type="password"
          value={current}
          onChange={setCurrent}
          required
        />
        <Field
          label="New password"
          type="password"
          value={next}
          onChange={setNext}
          required
          hint="At least 10 characters."
        />
        {pwError && <Notice tone="error">{pwError}</Notice>}
        {pwNotice && <Notice tone="success">{pwNotice}</Notice>}
        <div className="border-t border-divider pt-5">
          <Button
            type="submit"
            busy={savingPw}
            disabled={current === "" || next === ""}
          >
            Change password
          </Button>
        </div>
      </form>
    </div>
  );
}
