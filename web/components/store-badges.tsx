import { site } from "@/content/site";

/**
 * App Store / Google Play badges.
 *
 * Drawn as real markup — SVG logo plus live text in the brand face — rather
 * than raster badge art, so they stay crisp at any DPI, scale with the type,
 * and expose a proper accessible name.
 *
 * NOTE BEFORE LAUNCH: Apple and Google both require their own supplied badge
 * artwork under their marketing guidelines. Swap these for the official assets
 * (and the real store URLs in content/site.ts) when the apps are published.
 *
 * `variant="light"` is the white badge for dark surfaces, matching how the
 * official assets are supplied; `variant="dark"` is the black badge for white.
 */

type Variant = "dark" | "light";

const shell: Record<Variant, string> = {
  dark: "bg-ink text-white border-ink",
  light: "bg-surface text-ink border-surface focus-visible:outline-offset-4",
};

// Kept apart from `shell` so the pre-launch badge can drop them. A hover state
// on something that isn't a link is a lie told on mouseover.
const hover: Record<Variant, string> = {
  dark: "hover:bg-[#232323]",
  light: "hover:bg-[#eaf3ed]",
};

function Badge({
  href,
  variant,
  eyebrow,
  soonEyebrow,
  wordmark,
  label,
  children,
}: {
  href: string;
  variant: Variant;
  eyebrow: string;
  /** The eyebrow shown before the apps ship. Reads as one line with `wordmark`. */
  soonEyebrow: string;
  wordmark: string;
  label: string;
  children: React.ReactNode;
}) {
  const inner = (
    <>
      <span className="flex-none">{children}</span>
      <span className="flex flex-col text-left leading-none">
        <span className="text-[0.625rem] font-medium tracking-[0.04em] opacity-80">
          {site.stores.published ? eyebrow : soonEyebrow}
        </span>
        <span className="mt-[3px] text-[1.0625rem] font-bold tracking-label">
          {wordmark}
        </span>
      </span>
    </>
  );

  const shape = `inline-flex h-14 items-center gap-3 rounded-[13px] border px-4 ${shell[variant]}`;

  // Pre-launch it is a statement, not a control: a `<span>`, so it is out of
  // the tab order and nothing about it invites a click it can't honour. The
  // press and hover affordances only exist once the badge actually goes
  // somewhere. Dimmed a step so the primary call to action stays the loudest thing on
  // the page — this is a status line sitting under a real call to action.
  if (!site.stores.published) {
    // No aria-label: the visible text already reads "Coming soon to the App
    // Store", which is the whole message. Naming it again would only override
    // the words a screen reader would otherwise announce.
    return <span className={`${shape} opacity-70`}>{inner}</span>;
  }

  return (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      aria-label={label}
      className={`group ${shape} ${hover[variant]} transition-[background-color,transform] duration-200 ease-[var(--ease-out-quart)] active:scale-[0.98]`}
    >
      {inner}
    </a>
  );
}

export function AppStoreBadge({ variant = "dark" }: { variant?: Variant }) {
  return (
    <Badge
      href={site.stores.appStore}
      variant={variant}
      eyebrow="Download on the"
      soonEyebrow="Coming soon to the"
      wordmark="App Store"
      label="Download OkadaDrop on the App Store"
    >
      <svg viewBox="0 0 24 24" width="26" height="26" fill="currentColor" aria-hidden="true">
        <path d="M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.04.027-3.91 1.183-4.961 3.014-2.117 3.675-.546 9.103 1.519 12.09 1.013 1.454 2.208 3.09 3.792 3.039 1.52-.065 2.09-.987 3.935-.987 1.831 0 2.35.987 3.96.948 1.637-.026 2.676-1.48 3.676-2.948 1.156-1.688 1.636-3.325 1.662-3.415-.039-.013-3.182-1.221-3.22-4.857-.026-3.04 2.476-4.494 2.593-4.559-1.417-2.09-3.623-2.324-4.39-2.376-2-.156-3.675 1.09-4.61 1.09zM15.53 3.83c.843-1.012 1.4-2.427 1.245-3.83-1.207.052-2.662.805-3.532 1.818-.78.896-1.454 2.338-1.273 3.714 1.338.104 2.715-.688 3.559-1.701" />
      </svg>
    </Badge>
  );
}

export function GooglePlayBadge({ variant = "dark" }: { variant?: Variant }) {
  return (
    <Badge
      href={site.stores.googlePlay}
      variant={variant}
      eyebrow="Get it on"
      soonEyebrow="Coming soon on"
      wordmark="Google Play"
      label="Get OkadaDrop on Google Play"
    >
      {/* Four facets folding around the centre point at (13.5, 12). */}
      <svg viewBox="0 0 24 24" width="24" height="24" aria-hidden="true">
        <path d="M3.2 1.6 13.5 12 3.2 22.4Z" fill="#00A0FF" />
        <path d="M3.2 1.6 16.95 9.82 13.5 12Z" fill="#00E676" />
        <path d="M16.95 9.82 20.6 12l-3.65 2.18L13.5 12Z" fill="#FFCE00" />
        <path d="M3.2 22.4 13.5 12l3.45 2.18Z" fill="#FF3A44" />
      </svg>
    </Badge>
  );
}

export function StoreBadges({
  variant = "dark",
  className = "",
}: {
  variant?: Variant;
  className?: string;
}) {
  return (
    <div className={`flex flex-wrap gap-3 ${className}`}>
      <AppStoreBadge variant={variant} />
      <GooglePlayBadge variant={variant} />
    </div>
  );
}
