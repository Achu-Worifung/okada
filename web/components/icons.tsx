import type { SVGProps } from "react";

/**
 * The names this set draws.
 *
 * Declared here rather than in `content/site.ts`, where it used to live. That
 * file is the marketing site's copy — our name, tagline and social links — and
 * every component that wanted an icon name had to import from it. Type imports
 * are erased at build, so nothing leaked; but it meant the console and the
 * tracking page a fleet's customer opens both listed our own branding in their
 * import graph, which made the rule "white-label surfaces do not reach our
 * identity" unenforceable. A type belongs with the thing it describes.
 */
export type IconName =
  | "route"
  | "receipt"
  | "wallet"
  | "shield"
  | "signal"
  | "pin"
  | "package"
  | "clock"
  | "check"
  | "arrowRight"
  | "plus"
  | "copy"
  | "key"
  | "code"
  | "bolt"
  | "alert"
  | "mail"
  | "logout"
  | "chevronDown"
  | "chevronLeft"
  | "chevronRight"
  | "phone"
  | "star"
  | "bike"
  | "grid"
  | "users"
  | "refresh"
  | "search"
  | "whatsapp"
  | "instagram"
  | "x"
  | "facebook";


/**
 * One icon set for the whole site.
 *
 * Hand-drawn rather than pulled from a library so the stroke language matches
 * the app's 22px outline glyphs (DESIGN.md §5, Navigation) exactly, and so the
 * social marks sit in the same drawing style as everything else instead of
 * reading as four pasted brand logos. Every glyph is a 24px box, 1.75 stroke,
 * round caps and joins, painted in `currentColor`.
 */

const paths: Record<IconName, React.ReactNode> = {
  route: (
    <>
      <circle cx="5.25" cy="18.75" r="2.25" />
      <circle cx="18.75" cy="5.25" r="2.25" />
      <path d="M5.25 16.5c0-4 2.5-4.5 6.75-4.5s6.75-.5 6.75-4.5" />
    </>
  ),
  receipt: (
    <>
      <path d="M6 3h12v18l-2.4-1.6L13.2 21l-2.4-1.6L8.4 21 6 19.4V3Z" />
      <path d="M9.5 8.25h5M9.5 12.25h5" />
    </>
  ),
  wallet: (
    <>
      <rect x="3" y="5.5" width="18" height="14" rx="3.2" />
      <path d="M15.5 12.5H21" />
      <circle cx="16.4" cy="12.5" r=".95" fill="currentColor" stroke="none" />
    </>
  ),
  shield: (
    <>
      <path d="M12 3.25 19 6.1v5.15c0 4.4-2.9 7.8-7 9.5-4.1-1.7-7-5.1-7-9.5V6.1l7-2.85Z" />
      <path d="m9.1 11.9 2.1 2.1 3.9-4" />
    </>
  ),
  signal: (
    <>
      <path d="M2.6 9.3a13.4 13.4 0 0 1 18.8 0" />
      <path d="M6.1 12.9a8.5 8.5 0 0 1 11.8 0" />
      <path d="M9.6 16.5a3.6 3.6 0 0 1 4.8 0" />
      <circle cx="12" cy="19.9" r="1.1" fill="currentColor" stroke="none" />
    </>
  ),
  pin: (
    <>
      <path d="M12 21.2s7-5.7 7-11.2a7 7 0 1 0-14 0c0 5.5 7 11.2 7 11.2Z" />
      <circle cx="12" cy="9.8" r="2.5" />
    </>
  ),
  package: (
    <>
      <path d="m12 2.9 8.2 4.6v9L12 21.1 3.8 16.5v-9L12 2.9Z" />
      <path d="m3.8 7.5 8.2 4.6 8.2-4.6M12 12.1v9" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="8.9" />
      <path d="M12 6.9V12l3.4 2" />
    </>
  ),
  check: <path d="m4.6 12.4 5 5 9.8-10.8" />,
  arrowRight: <path d="M4 12h15m-6-6 6 6-6 6" />,
  plus: <path d="M12 5.2v13.6M5.2 12h13.6" />,
  copy: (
    <>
      <rect x="9" y="9" width="11" height="11" rx="2.8" />
      <path d="M15.2 5.9V5.2a1.9 1.9 0 0 0-1.9-1.9H5.2A1.9 1.9 0 0 0 3.3 5.2v8.1a1.9 1.9 0 0 0 1.9 1.9h.7" />
    </>
  ),
  key: (
    <>
      <circle cx="7.6" cy="16.4" r="3.9" />
      <path d="m10.4 13.6 8.2-8.2M15.4 8.6l2.4 2.4M18.4 5.6l2.2 2.2" />
    </>
  ),
  code: (
    <path d="m8.6 8.4-4.6 3.6 4.6 3.6M15.4 8.4l4.6 3.6-4.6 3.6M13.4 4.8l-2.8 14.4" />
  ),
  bolt: <path d="M13.4 2.8 5.2 13.4h5.6l-.6 7.8 8.2-10.6h-5.6l.6-7.8Z" />,
  alert: (
    <>
      <path d="M12 4.2 21.2 19.8H2.8L12 4.2Z" />
      <path d="M12 10.2v4.1" />
      <circle cx="12" cy="17.1" r=".95" fill="currentColor" stroke="none" />
    </>
  ),
  mail: (
    <>
      <rect x="2.8" y="5.2" width="18.4" height="13.6" rx="3" />
      <path d="m3.6 7.4 7.2 5.1a2 2 0 0 0 2.4 0l7.2-5.1" />
    </>
  ),
  logout: (
    <>
      <path d="M14.4 4.6H6.8a2 2 0 0 0-2 2v10.8a2 2 0 0 0 2 2h7.6" />
      <path d="M17.6 8.4 21.2 12l-3.6 3.6M20.6 12h-9.8" />
    </>
  ),
  chevronDown: <path d="m6 9.5 6 6 6-6" />,
  chevronLeft: <path d="m15 5.5-6 6.5 6 6.5" />,
  chevronRight: <path d="m9 5.5 6 6.5-6 6.5" />,
  phone: (
    <path d="M6.6 3h2.9l1.5 3.9-2 1.5a12.3 12.3 0 0 0 6.6 6.6l1.5-2 3.9 1.5v2.9a2 2 0 0 1-2.2 2A17.2 17.2 0 0 1 4.6 5.2 2 2 0 0 1 6.6 3Z" />
  ),
  star: (
    <path d="m12 3.4 2.63 5.4 5.87.85-4.25 4.16 1 5.87L12 17.13 6.75 19.68l1-5.87L3.5 9.65l5.87-.85L12 3.4Z" />
  ),
  bike: (
    <>
      <circle cx="5.5" cy="16.8" r="3.7" />
      <circle cx="18.5" cy="16.8" r="3.7" />
      <path d="M5.5 16.8 9.4 8.6h5.2l3.9 8.2M14.6 8.6l1.3-2.9h2.6M8.4 8.6h5.6" />
    </>
  ),
  grid: (
    <>
      <rect x="3.5" y="3.5" width="7" height="7" rx="1.8" />
      <rect x="13.5" y="3.5" width="7" height="7" rx="1.8" />
      <rect x="3.5" y="13.5" width="7" height="7" rx="1.8" />
      <rect x="13.5" y="13.5" width="7" height="7" rx="1.8" />
    </>
  ),
  users: (
    <>
      <circle cx="9" cy="8" r="3.4" />
      <path d="M3.5 19.5c0-3 2.5-4.8 5.5-4.8s5.5 1.8 5.5 4.8" />
      <path d="M16 5.1a3.4 3.4 0 0 1 0 6.6M17.5 14.9c2.3.5 3.9 2.2 3.9 4.6" />
    </>
  ),
  refresh: (
    <>
      <path d="M20 12a8 8 0 1 1-2.3-5.6" />
      <path d="M20 4v4h-4" />
    </>
  ),
  search: (
    <>
      <circle cx="10.5" cy="10.5" r="6.5" />
      <path d="m20 20-4.8-4.8" />
    </>
  ),
  whatsapp: (
    <>
      <path d="M20.6 11.9a8.6 8.6 0 0 1-12.8 7.5L3.4 20.6l1.3-4.3A8.6 8.6 0 1 1 20.6 11.9Z" />
      <path d="M9.2 8.7h1.3l.8 2-.9.8a6.1 6.1 0 0 0 3.2 3.2l.8-.9 2 .8v1.3a1 1 0 0 1-1.1 1 8.4 8.4 0 0 1-7.1-7.1 1 1 0 0 1 1-1.1Z" />
    </>
  ),
  instagram: (
    <>
      <rect x="3.2" y="3.2" width="17.6" height="17.6" rx="5.2" />
      <circle cx="12" cy="12" r="4" />
      <circle cx="17" cy="7" r="1.05" fill="currentColor" stroke="none" />
    </>
  ),
  x: <path d="M4.6 4.6 19.4 19.4M19.4 4.6 4.6 19.4" />,
  facebook: (
    <>
      <circle cx="12" cy="12" r="8.9" />
      <path d="M14.6 8.3h-1.4a1.6 1.6 0 0 0-1.6 1.6v1.8m-1.6 0h4.6m-3 0v8" />
    </>
  ),
};

export type IconProps = SVGProps<SVGSVGElement> & {
  name: IconName;
  size?: number | string;
  strokeWidth?: number;
};

export function Icon({ name, size = 24, strokeWidth = 1.75, ...rest }: IconProps) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...rest}
    >
      {paths[name]}
    </svg>
  );
}

/** The OkadaDrop mark: the green pip, the only thing on a OkadaDrop map that moves. */
export function SomaMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 28 28" width="28" height="28" className={className} aria-hidden="true">
      <circle cx="14" cy="14" r="13" className="fill-current opacity-15" />
      <circle cx="14" cy="14" r="8.5" className="fill-current opacity-30" />
      <circle cx="14" cy="14" r="4.25" className="fill-current" />
    </svg>
  );
}
