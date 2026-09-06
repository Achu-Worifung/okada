import { readFile } from "node:fs/promises";
import path from "node:path";
import { ImageResponse } from "next/og";
import { site } from "@/content/site";

export const alt = `${site.name} — ${site.tagline}`;
export const size = { width: 1200, height: 630 };
export const contentType = "image/png";
// Baked into the export as a PNG. The card is the same for every visitor, so
// there is nothing to render per request — which is what lets the site ship
// with no Node process at all.
export const dynamic = "force-static";

/**
 * Share card. Rendered at build time from the same tokens as the site, in the
 * app's own Hanken Grotesk (read from assets/fonts, the OFL copies bundled
 * with the Flutter app) so the card and the page are the same brand.
 */
export default async function OpengraphImage() {
  const fontsDir = path.join(process.cwd(), "assets", "fonts");
  const [extraBold, medium] = await Promise.all([
    readFile(path.join(fontsDir, "HankenGrotesk-ExtraBold.ttf")),
    readFile(path.join(fontsDir, "HankenGrotesk-Medium.ttf")),
  ]);

  return new ImageResponse(
    (
      <div
        style={{
          width: "100%",
          height: "100%",
          display: "flex",
          flexDirection: "column",
          justifyContent: "space-between",
          backgroundColor: "#0d2317",
          padding: "72px 80px",
          fontFamily: "Hanken",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <div
            style={{
              width: 44,
              height: 44,
              borderRadius: 999,
              backgroundColor: "#3dd98b",
              display: "flex",
            }}
          />
          <div style={{ fontSize: 40, fontWeight: 800, color: "#f2f9f4", letterSpacing: "-0.03em" }}>
            {site.name}
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column" }}>
          <div
            style={{
              fontSize: 82,
              fontWeight: 800,
              lineHeight: 1.04,
              letterSpacing: "-0.035em",
              color: "#f2f9f4",
              display: "flex",
              flexDirection: "column",
            }}
          >
            <span>Dispatch, track and prove</span>
            <span style={{ color: "#3dd98b" }}>every delivery.</span>
          </div>
          <div
            style={{
              marginTop: 28,
              fontSize: 30,
              fontWeight: 500,
              color: "#bacac0",
              maxWidth: 880,
            }}
          >
            The dispatch, tracking and proof-of-delivery software Ghanaian delivery
            fleets run on. Your riders, your brand, your licence.
          </div>
        </div>

        <div style={{ display: "flex", alignItems: "center", gap: 20 }}>
          <div style={{ height: 3, width: 120, backgroundColor: "#3dd98b", display: "flex" }} />
          <div style={{ fontSize: 24, fontWeight: 800, color: "#9bada2", letterSpacing: "0.02em" }}>
            Built in Accra · Priced in cedis
          </div>
        </div>
      </div>
    ),
    {
      ...size,
      fonts: [
        { name: "Hanken", data: extraBold, weight: 800, style: "normal" },
        { name: "Hanken", data: medium, weight: 500, style: "normal" },
      ],
    }
  );
}
