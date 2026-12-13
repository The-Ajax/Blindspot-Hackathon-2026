import Link from "next/link";
import { t } from "../../lib/i18n";

/** Footer for the reading pages (not the review workspace). */
export default function SiteFooter() {
  return (
    <footer className="site-footer no-print">
      <div className="site-footer-inner">
        <div>
          <Link href="/" className="brand" translate="no" aria-label={t.nav.homeLabel}>
            {t.brand}
          </Link>
          <p>{t.landing.footerNote}</p>
        </div>
        <nav aria-label="Footer">
          <Link href="/compare">{t.nav.compare}</Link>
          <Link href="/analysis">{t.nav.review}</Link>
          <Link href="/about">{t.nav.about}</Link>
        </nav>
        <p className="site-footer-note">{t.version}</p>
      </div>
    </footer>
  );
}
