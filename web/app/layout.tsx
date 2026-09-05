import type { Viewport } from "next";
import { Hanken_Grotesk } from "next/font/google";
import { ScrollReveal } from "@/components/scroll-reveal";
import "./globals.css";

/**
 * Hanken Grotesk, the app's own family (DESIGN.md §3). One family for the whole
 * site — hierarchy comes from the weight jump (800 → 500), never from a second
 * typeface. Self-hosted and subset by next/font, with metric-matched fallbacks,
 * so there's no layout shift and no runtime request to a font CDN.
 */
const hanken = Hanken_Grotesk({
  subsets: ["latin"],
  display: "swap",
  variable: "--font-hanken",
});

/**
 * The shell every page shares: the font, the design tokens, the skip link and
 * the motion bootstrap. Nothing here says who we are.
 *
 * That is the point. This layout wraps three audiences with nothing in common
 * — our own public site, a fleet's console, and the tracking page a fleet's
 * customer's customer opens — and only the first of those should ever see our
 * name. Site metadata and structured data therefore live in
 * `app/(marketing)/layout.tsx`, which only our own pages inherit.
 */
export const viewport: Viewport = {
  themeColor: "#0d2317",
  colorScheme: "light",
  // The console's bottom tab bar pads itself with env(safe-area-inset-bottom)
  // so it clears the home indicator. Without `cover` that inset resolves to 0
  // on every device, so the padding was decorative and the bar sat under the
  // indicator. `page` below takes the insets on the sides to match.
  viewportFit: "cover",
};

/**
 * Motion bootstrap. Runs before first paint.
 *
 * The page is fully visible by default; this is the only thing that opts it
 * in to reveal animations, and it does so only when JS is running and the user
 * has not asked for reduced motion. A crawler, a headless renderer or a
 * reduced-motion user therefore always gets the whole page.
 *
 * It deliberately touches nothing React renders — just one attribute on <html>
 * — so hydration stays clean. ScrollReveal takes over after hydration and
 * clears the fallback timer; if it never mounts, the timer strips the opt-in
 * and the page reverts to fully visible.
 */
const revealScript = `(function(){
try{
if(window.matchMedia('(prefers-reduced-motion: reduce)').matches)return;
document.documentElement.setAttribute('data-anim','on');
window.__somaRevealFallback=setTimeout(function(){
  document.documentElement.removeAttribute('data-anim');
},2500);
}catch(e){document.documentElement.removeAttribute('data-anim');}
})();`;

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    // suppressHydrationWarning: revealScript sets data-anim on <html> before
    // React hydrates. That single attribute is the intended difference.
    <html lang="en-GH" className={hanken.variable} suppressHydrationWarning>
      <body className="antialiased">
        <a
          href="#main"
          className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-40 focus:rounded-button focus:bg-signal focus:px-5 focus:py-3 focus:text-small focus:font-bold focus:text-white"
        >
          Skip to content
        </a>
        {children}
        <ScrollReveal />
        <script dangerouslySetInnerHTML={{ __html: revealScript }} />
      </body>
    </html>
  );
}
