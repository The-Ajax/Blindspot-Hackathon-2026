import Link from "next/link";
import {
  ArrowRight,
  ArrowUpRight,
  Files,
  Languages,
  ScanText,
  ShieldCheck,
} from "lucide-react";
import Workspace from "./components/Workspace";
import { ScrollReveal, RecordRibbon } from "./components/LandingMotion";
const analysisNavLinks = [
  { href: "#how-it-works", label: "How it works" },
  { href: "#evidence", label: "Source evidence" },
  { href: "#privacy", label: "Privacy" },
  { href: "/analysis", label: "Analysis workspace" },
];
export default function Home() {
  return (
    <div className="landing">
      <header className="landing-nav">
        <Link href="/" className="landing-brand" aria-label="The Discretion home">
          The Discretion<span>✦</span>
        </Link>
        <nav aria-label="Main navigation">
          {analysisNavLinks.map((item) =>
            item.href.startsWith("#") ? (
              <a key={item.href} href={item.href}>
                {item.label}
              </a>
            ) : (
              <Link key={item.href} href={item.href}>
                {item.label}
              </Link>
            ),
          )}
        </nav>
        <a className="landing-button light" href="#upload">
          Compare records <ArrowRight size={18} />
        </a>
      </header>
      <section className="landing-hero">
        <div className="landing-container hero-grid">
          <div className="hero-copy">
            <p className="hero-kicker">
              For international adoptees exploring their records
            </p>
            <h1>
              Bring your records
              <br />
              into perspective.
              <br />
              <em>One passage at a time.</em>
            </h1>
            <p className="hero-description">
              Your story may be recorded differently across languages and
              documents. Bring Korean and English adoption records together, see
              what differs, and follow each difference back to its source.
            </p>
            <div className="hero-actions">
              <a className="landing-button light" href="#upload">
                Compare your records <ArrowRight size={18} />
              </a>
              <a className="text-link" href="#how-it-works">
                See how it works <ArrowUpRight size={17} />
              </a>
            </div>
            <div className="hero-bottom">
              <span>Start with the records you have</span>
              <p>
                Korean + English <span>·</span> Original scans <span>·</span>{" "}
                Source-based comparison
              </p>
            </div>
          </div>
          <div className="hero-evidence">
            <div className="evidence-tabs">
              <span>Birth date</span>
              <span>Name</span>
              <span>Family background</span>
            </div>
            <div className="example-label">
              <span>Two records, side by side</span>
              <b>SYNTHETIC DEMO</b>
            </div>
            <h2>
              A different date.
              <br />
              Two original sources.
            </h2>
            <div className="example-difference">
              <strong>Birth-date discrepancy</strong>
              <p>
                March 12, 1984 <span>↔</span> May 1, 1984
              </p>
            </div>
            <div className="example-reference">
              <Files size={21} />
              <div>
                <strong>Korean intake record</strong>
                <span>Issued March 15, 1984</span>
              </div>
            </div>
            <div className="example-reference">
              <Files size={21} />
              <div>
                <strong>Overseas adoption summary</strong>
                <span>Issued June 1, 1984</span>
              </div>
            </div>
            <p className="example-note">
              Fictional records. A difference requires review; it does not
              establish which record is correct.
            </p>
            <a href="#upload" className="text-link">
              Explore the synthetic demo <ArrowUpRight size={15} />
            </a>
          </div>
        </div>
        <div className="landing-container hero-trust">
          <span>
            <Languages size={16} /> Korean and English records
          </span>
          <span>
            <ScanText size={16} /> Traceable source passages
          </span>
          <span>
            <ShieldCheck size={16} /> Your review, in context
          </span>
        </div>
      </section>
      <RecordRibbon />
      <section id="upload" className="upload-section">
        <ScrollReveal>
          <div className="landing-container">
            <p className="section-kicker">FROM PAPERWORK TO PERSPECTIVE</p>
            <h2>Start with your two documents.</h2>
            <p className="section-intro">
              Upload the record you want to understand or translate alongside
              the record you want to compare it with. The backend reads Korean
              and English; this workspace presents the extracted passages and
              differences for review.
            </p>
            <div className="upload-explainer">
              <span>
                <b>01</b> Korean or original-language record
              </span>
              <span>
                <b>02</b> English or comparison record
              </span>
            </div>
            <Workspace />
          </div>
        </ScrollReveal>
      </section>
      <section id="how-it-works" className="how-section">
        <ScrollReveal>
          <div className="landing-container">
            <p className="section-kicker">A CLEARER WAY TO REVIEW</p>
            <h2>
              Keep the context.
              <br />
              Follow the evidence.
            </h2>
            <p className="section-intro">
              A simple path from scattered scans to a comparison you can read,
              revisit, and share.
            </p>
            <div className="folder-grid">
              {[
                {
                  number: "01",
                  title: "Bring your records together",
                  body: "Upload at least two scans. Add a title and the date each document was issued or created.",
                  color: "blue",
                },
                {
                  number: "02",
                  title: "Compare across languages",
                  body: "The backend extracts recorded names, dates, locations and family descriptions, accounting for name variations.",
                  color: "green",
                },
                {
                  number: "03",
                  title: "Review the original passages",
                  body: "Open each flagged difference beside its two source images. Print a report with references for further review.",
                  color: "peach",
                },
              ].map((c) => (
                <article key={c.number} className={`folder ${c.color}`}>
                  <span className="folder-tab">{c.number}</span>
                  <p className="folder-kicker">The Discretion / Your review</p>
                  <h3>{c.title}</h3>
                  <p>{c.body}</p>
                  <a href="#upload">
                    Start your comparison <ArrowUpRight size={16} />
                  </a>
                </article>
              ))}
            </div>
          </div>
        </ScrollReveal>
      </section>
      <section id="evidence" className="evidence-section">
        <ScrollReveal>
          <div className="landing-container evidence-grid">
            <div>
              <p className="section-kicker">THE SOURCE STAYS IN VIEW</p>
              <h2>
                See the difference.
                <br />
                Read what surrounds it.
              </h2>
              <p>
                Names can change in spelling between languages. Dates and family
                descriptions can differ across records. The Discretion puts each
                flagged passage beside its source so you can consider it in
                context.
              </p>
              <Link className="landing-button light" href="/analysis">
                Open analysis workspace <ArrowRight size={18} />
              </Link>
            </div>
            <div className="evidence-points">
              <article>
                <span>01</span>
                <div>
                  <h3>Two source viewers</h3>
                  <p>
                    Review the original images side by side, with zoom and
                    highlighted passages.
                  </p>
                </div>
              </article>
              <article>
                <span>02</span>
                <div>
                  <h3>A chronological view</h3>
                  <p>
                    Follow when each record was created and which values appear
                    in each document.
                  </p>
                </div>
              </article>
              <article>
                <span>03</span>
                <div>
                  <h3>A report you can revisit</h3>
                  <p>
                    Print or save the differences with document dates, source
                    references, and review notes.
                  </p>
                </div>
              </article>
            </div>
          </div>
        </ScrollReveal>
      </section>
      <section id="privacy" className="privacy-section">
        <ScrollReveal>
          <div className="landing-container privacy-grid">
            <div>
              <p className="section-kicker">A THOUGHTFUL PLACE TO BEGIN</p>
              <h2>
                Your records deserve
                <br />a careful reading.
              </h2>
            </div>
            <div>
              <h3>Clear language. Clear limits.</h3>
              <p>
                A discrepancy does not establish fraud, wrongdoing, or which
                document is accurate. No overall fraud score or
                identity-verification result is presented.
              </p>
              <h3>Know where your documents go.</h3>
              <p>
                Images and results are kept in this page’s memory. Real analysis
                sends your files to the configured backend; its storage
                practices are managed separately. Clear session removes your
                local documents and results.
              </p>
            </div>
          </div>
        </ScrollReveal>
      </section>
      <footer className="landing-footer">
        <div className="landing-container">
          <div>
            <Link href="/" className="landing-brand">
              The Discretion<span>✦</span>
            </Link>
            <p>
              Korean and English adoption records.
              <br />
              Evidence you can review, in context.
            </p>
          </div>
          <div>
            <span>YOUR WORKSPACE</span>
            <a href="#upload">Upload records</a>
            <Link href="/analysis">Analyze documents</Link>
            <a href="#how-it-works">How it works</a>
          </div>
          <div>
            <span>REVIEW WITH CARE</span>
            <a href="#privacy">Privacy and limitations</a>
            <a href="#evidence">Source evidence</a>
            <p>Records, in perspective.</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
