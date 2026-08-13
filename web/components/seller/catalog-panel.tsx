"use client";

import { useState } from "react";
import { AttributesPanel } from "@/components/seller/attributes-panel";
import { ItemsPanel } from "@/components/seller/items-panel";
import type { StoreItem } from "@/lib/seller-api";

const VIEWS = [
  { id: "items", label: "Items" },
  { id: "options", label: "Options" },
] as const;

type View = (typeof VIEWS)[number]["id"];

/**
 * The Catalog tab: what the shop sells, and the vocabulary it sells it in.
 *
 * Two views under one tab rather than two tabs. The shell's navigation drops to
 * a bottom bar on a phone, where a sixth destination costs every other one
 * about eight points of width — and "Options" is not a peer of Orders and
 * Store. It is a setting *of* the catalog, used once at setup and rarely after,
 * which is exactly what a secondary switch is for.
 */
export function CatalogPanel({
  token,
  items,
  onChanged,
  onAuthError,
}: {
  token: string;
  items: StoreItem[];
  onChanged: () => void;
  onAuthError: () => void;
}) {
  const [view, setView] = useState<View>("items");

  return (
    <div>
      <div
        role="tablist"
        aria-label="Catalog"
        className="mb-6 inline-flex rounded-field border border-border p-1"
      >
        {VIEWS.map((entry) => {
          const selected = entry.id === view;
          return (
            <button
              key={entry.id}
              role="tab"
              type="button"
              aria-selected={selected}
              onClick={() => setView(entry.id)}
              className={`h-10 rounded-[10px] px-4 text-small font-bold transition-colors duration-150 ${
                selected
                  ? "bg-tint text-tint-ink"
                  : "text-secondary hover:text-ink"
              }`}
            >
              {entry.label}
            </button>
          );
        })}
      </div>

      {view === "items" ? (
        <ItemsPanel
          token={token}
          items={items}
          onChanged={onChanged}
          onAuthError={onAuthError}
        />
      ) : (
        <AttributesPanel token={token} onAuthError={onAuthError} />
      )}
    </div>
  );
}
