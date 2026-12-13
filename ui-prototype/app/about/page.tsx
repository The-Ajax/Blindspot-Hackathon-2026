import Link from "next/link";
import { ArrowRight } from "lucide-react";
import AppHeader from "../components/AppHeader";
import SiteFooter from "../components/SiteFooter";
import { t } from "../../lib/i18n";

export const metadata = { title: "About — The Discretion" };

/** Background content preserved from the earlier landing page, in plain language. */
export default function AboutPage() {
  const a = t.about;
  return (
    <>
      <AppHeader />
      <main id="main" className="about-main">
        <h1>{a.title}</h1>
        <p className="lead">{a.lead}</p>

        <section aria-labelledby="what-heading">
          <h2 id="what-heading">{a.whatHeading}</h2>
          <ul className="plain-list">
            {a.whatItems.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="how-heading">
          <h2 id="how-heading">{a.howHeading}</h2>
          <ol className="how-steps">
            {a.howSteps.map((step) => (
              <li key={step.title}>
                <h3>{step.title}</h3>
                <p>{step.body}</p>
              </li>
            ))}
          </ol>
        </section>

        <section aria-labelledby="limits-heading">
          <h2 id="limits-heading">{a.limitsHeading}</h2>
          <ul className="plain-list">
            {a.limits.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="privacy-heading">
          <h2 id="privacy-heading">{a.privacyHeading}</h2>
          <ul className="plain-list">
            {a.privacy.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        </section>

        <Link className="button button-primary button-large" href="/compare">
          {a.start} <ArrowRight size={22} aria-hidden="true" />
        </Link>
      </main>
      <SiteFooter />
    </>
  );
}
