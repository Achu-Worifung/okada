import { Icon, SomaMark } from "@/components/icons";
import { footer, site } from "@/content/site";

export function SiteFooter() {
  return (
    <footer className="on-field bg-ink text-on-field">
      <div className="page py-16 lg:py-20">
        <div className="grid gap-12 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.8fr)]">
          <div>
            <div className="flex items-center gap-2.5">
              <SomaMark className="text-signal-bright" />
              <span className="text-[1.375rem] font-extrabold tracking-[-0.035em]">
                {site.name}
              </span>
            </div>
            <p className="measure-tight mt-4 text-body text-on-field-muted">
              {footer.blurb}
            </p>

            <ul className="mt-7 flex gap-2.5">
              {footer.socials.map((social) => (
                <li key={social.label}>
                  <a
                    href={social.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={`${site.name} on ${social.label}`}
                    className="grid h-11 w-11 place-items-center rounded-full border border-[#2a2a2a] text-on-field-muted transition-colors duration-200 hover:border-signal-bright hover:text-signal-bright"
                  >
                    <Icon name={social.icon} size={19} />
                  </a>
                </li>
              ))}
            </ul>
          </div>

          <nav aria-label="Footer" className="grid grid-cols-2 gap-8 sm:grid-cols-4">
            {footer.columns.map((column) => (
              <div key={column.title}>
                <h2 className="text-small font-extrabold tracking-[-0.01em] text-on-field">
                  {column.title}
                </h2>
                {/* py-3 on the anchors, not gaps between them: the hit area
                    reaches 45px without leaving dead strips between links. */}
                <ul className="mt-1 flex flex-col">
                  {column.links.map((link) => (
                    <li key={link.label}>
                      <a
                        href={link.href}
                        className="block py-3 text-small text-on-field-muted transition-colors duration-150 hover:text-on-field"
                      >
                        {link.label}
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </nav>
        </div>

        <div className="mt-14 flex flex-col gap-4 border-t border-[#242424] pt-7 sm:flex-row sm:items-center sm:justify-between">
          <p className="text-micro text-on-field-muted">
            © {new Date().getFullYear()} {site.name}. All rights reserved.
          </p>
          <p className="flex items-center gap-2 text-micro font-semibold text-on-field-muted">
            <span className="h-1.5 w-1.5 rounded-full bg-signal-bright" aria-hidden="true" />
            {footer.madeIn}
          </p>
        </div>
      </div>
    </footer>
  );
}
