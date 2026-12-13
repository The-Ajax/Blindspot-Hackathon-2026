"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { t } from "../../lib/i18n";

const LINKS = [
  { href: "/", label: t.nav.home },
  { href: "/compare", label: t.nav.compare },
  { href: "/analysis", label: t.nav.review },
  { href: "/about", label: t.nav.about },
] as const;

/** The same top bar on every page, so people always know where they are. */
export default function AppHeader({
  wide = false,
  width,
}: {
  wide?: boolean;
  /** "page" aligns the bar with a page that uses the shared 90%-wide frame. */
  width?: "page";
}) {
  const pathname = usePathname();
  return (
    <header className={`app-header no-print${wide ? " is-wide" : ""}${width === "page" ? " is-page" : ""}`}>
      <div className="app-header-inner">
        <Link href="/" className="brand" translate="no" aria-label={t.nav.homeLabel}>
          {t.brand}
        </Link>
        <nav aria-label={t.nav.label} className="app-nav">
          {LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              aria-current={pathname === link.href ? "page" : undefined}
            >
              {link.label}
            </Link>
          ))}
        </nav>
      </div>
    </header>
  );
}
