import Link from "next/link";
import { ArrowRight } from "lucide-react";
import AppHeader from "./components/AppHeader";
import SiteFooter from "./components/SiteFooter";
import TryExampleButton from "./components/TryExampleButton";
import { t } from "../lib/i18n";

export const metadata = { title: t.landing.pageTitle };

export default function HomePage() {
  const l = t.landing;
  const p = l.preview;
  return (
    <>
      <AppHeader />
      <main id="main" className="landing">
        <section className="hero" aria-labelledby="hero-title">
          <div className="hero-copy">
            <h1 id="hero-title">{l.title}</h1>
            <p className="hero-lead">{l.lead}</p>
            <div className="hero-actions">
              <Link className="button button-primary button-large" href="/compare">
                {l.getStarted} <ArrowRight size={20} aria-hidden="true" />
              </Link>
              <TryExampleButton className="button button-secondary button-large" />
            </div>
            <p className="hero-note">{l.exampleNote}</p>
          </div>

          {/* A drawing of the product doing its one job: two pages, one
              difference, marked with the highlighter on both. */}
          <figure className="preview" aria-label={p.label}>
            <div className="sheet sheet-ko" lang="ko" aria-hidden="true">
              <p className="sheet-title">{p.koreanTitle}</p>
              <p className="sheet-date">{p.koreanDate}</p>
              <dl>
                {p.koreanRows.map(([label, value], index) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{index === 1 ? <span className="sweep sweep-1">{value}</span> : value}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <div className="sheet sheet-en" aria-hidden="true">
              <p className="sheet-title">{p.englishTitle}</p>
              <p className="sheet-date">{p.englishDate}</p>
              <dl>
                {p.englishRows.map(([label, value], index) => (
                  <div key={label}>
                    <dt>{label}</dt>
                    <dd>{index === 1 ? <span className="sweep sweep-2">{value}</span> : value}</dd>
                  </div>
                ))}
              </dl>
            </div>
            <figcaption className="margin-note">
              <span className="margin-note-number" aria-hidden="true">
                1
              </span>
              <span className="margin-note-text">
                <strong>{p.noteTitle}</strong>
                <span className="urgency urgency-important">
                  <span className="dot" aria-hidden="true" />
                  {p.noteUrgency}
                </span>
                <span className="margin-note-body">{p.noteBody}</span>
              </span>
            </figcaption>
          </figure>
        </section>

        <section className="how" aria-labelledby="how-title">
          <div className="section-head">
            <h2 id="how-title">{l.howHeading}</h2>
          </div>
          <ol className="steps">
            {l.steps.map((step, index) => (
              <li key={step.title}>
                <span className="step-number" aria-hidden="true">
                  {index + 1}
                </span>
                <h3>{step.title}</h3>
                <p>{step.body}</p>
              </li>
            ))}
          </ol>
        </section>

        <section className="honest" aria-labelledby="honest-title">
          <div className="honest-inner">
            <h2 id="honest-title">{l.honestHeading}</h2>
            <div className="honest-grid">
              <div>
                <h3>{l.canHeading}</h3>
                <ul className="honest-list is-can">
                  {l.can.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h3>{l.cannotHeading}</h3>
                <ul className="honest-list">
                  {l.cannot.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </section>

        <section className="closing" aria-labelledby="closing-title">
          <div>
            <h2 id="closing-title">{l.closingHeading}</h2>
            <p>{l.closingBody}</p>
          </div>
          <div className="closing-actions">
            <TryExampleButton className="button button-primary button-large" />
            <Link className="button button-quiet button-large" href="/compare">
              {t.nav.compare}
            </Link>
          </div>
        </section>
      </main>
      <SiteFooter />
    </>
  );
}
