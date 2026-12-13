"use client";
import { useEffect, useMemo, useRef, useState, type CSSProperties } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  CircleCheck,
  FlaskConical,
  Info,
  Pencil,
  Printer,
  RotateCcw,
} from "lucide-react";
import type { Finding, Review, Source } from "../../lib/data/contract";
import { plainTitle, shortTitle, type ReviewStatus } from "../../lib/findings";
import { formatDate, t } from "../../lib/i18n";
import AppHeader from "./AppHeader";
import DocumentViewer, { type Highlight, type PageMark } from "./DocumentViewer";
import FindingCard from "./FindingCard";
import TryExampleButton from "./TryExampleButton";
import PrintReport from "./PrintReport";
import { useConfirm } from "./ConfirmProvider";
import { useSession } from "./SessionProvider";

type Filter = "all" | ReviewStatus;
type Panel = "document" | "differences";
const FILTERS: Filter[] = ["all", "open", "later", "done"];

/** Prefer the side that has a location so the first view shows evidence. */
function primarySource(finding: Finding): Source {
  return !finding.a.box && finding.b.box ? finding.b : finding.a;
}

export default function ReviewWorkspace() {
  const session = useSession();
  const { review } = session;
  if (!review) return <NothingToReview />;
  // A new review (new case or new comparison) starts with fresh view state.
  return <Workspace key={`${review.caseId}:${review.generatedAt}`} review={review} />;
}

function NothingToReview() {
  return (
    <>
      <AppHeader />
      <main id="main" className="start-main">
        <section className="panel empty-review">
          <h1>{t.review.nothingTitle}</h1>
          <p>{t.review.nothingBody}</p>
          <div className="button-row">
            <Link className="button button-primary button-large" href="/compare">
              {t.review.nothingAction}
            </Link>
            <TryExampleButton className="button button-secondary button-large" />
          </div>
        </section>
      </main>
    </>
  );
}

function Workspace({ review }: { review: Review }) {
  const router = useRouter();
  const confirm = useConfirm();
  const session = useSession();
  const { statuses, notes, selectedId, setSelectedId, work } = session;
  const findings = review.findings;
  const total = findings.length;

  const selectedIndex = findings.findIndex((finding) => finding.id === selectedId);
  const selected = selectedIndex >= 0 ? findings[selectedIndex] : null;
  const [shownDocId, setShownDocId] = useState<string>(() =>
    selected ? primarySource(selected).docId : review.documents[0].id,
  );
  const [panel, setPanel] = useState<Panel>("differences");
  const [filter, setFilter] = useState<Filter>("all");
  const [split, setSplit] = useState(60);
  const [announcement, setAnnouncement] = useState("");
  const workspaceRef = useRef<HTMLDivElement>(null);
  const headerRefs = useRef(new Map<string, HTMLButtonElement>());
  const focusAfterSelect = useRef<string | null>(null);

  const statusOf = (id: string): ReviewStatus => statuses[id] ?? "open";
  const counts: Record<Filter, number> = {
    all: total,
    open: findings.filter((finding) => statusOf(finding.id) === "open").length,
    later: findings.filter((finding) => statusOf(finding.id) === "later").length,
    done: findings.filter((finding) => statusOf(finding.id) === "done").length,
  };
  const allDone = total > 0 && counts.done === total;
  const visible = useMemo(
    () =>
      findings.filter((finding) =>
        filter === "all" ? true : (statuses[finding.id] ?? "open") === filter,
      ),
    [findings, filter, statuses],
  );

  useEffect(() => {
    const id = focusAfterSelect.current;
    if (!id) return;
    focusAfterSelect.current = null;
    const button = headerRefs.current.get(id);
    button?.focus();
    button?.scrollIntoView({ block: "nearest", behavior: "auto" });
  }, [selectedId]);

  function announce(finding: Finding) {
    setAnnouncement(
      t.review.selectedAnnouncement(findings.indexOf(finding) + 1, total, plainTitle(finding)),
    );
  }

  function select(finding: Finding, options: { focus?: boolean } = {}) {
    if (filter !== "all" && statusOf(finding.id) !== filter) setFilter("all");
    setSelectedId(finding.id);
    setShownDocId(primarySource(finding).docId);
    announce(finding);
    if (options.focus) focusAfterSelect.current = finding.id;
  }

  function toggle(finding: Finding) {
    if (finding.id === selectedId) setSelectedId(null);
    else select(finding);
  }

  function showSource(source: Source) {
    setShownDocId(source.docId);
    setPanel("document");
  }

  function doneAndNext(finding: Finding) {
    session.setStatus(finding.id, "done");
    const next = findings[findings.indexOf(finding) + 1];
    if (next) select(next, { focus: true });
  }

  async function startOver() {
    if (
      (work.any || session.uploads.length > 0) &&
      !(await confirm({
        title: t.confirm.discardTitle,
        body: work.any
          ? t.confirm.discardBody(work.marks, work.notes)
          : t.confirm.discardDocuments,
        confirmLabel: t.confirm.discard,
        cancelLabel: t.confirm.keep,
      }))
    )
      return;
    session.clearAll();
    router.push("/compare");
  }

  function resizeAt(clientX: number) {
    const bounds = workspaceRef.current?.getBoundingClientRect();
    if (!bounds) return;
    setSplit(Math.max(40, Math.min(72, ((clientX - bounds.left) / bounds.width) * 100)));
  }

  const highlightFor = (docId: string): Highlight | null => {
    if (!selected) return null;
    const source =
      selected.a.docId === docId ? selected.a : selected.b.docId === docId ? selected.b : null;
    if (!source) return null;
    return { findingId: selected.id, box: source.box, blockId: source.blockId, value: source.value };
  };
  const marksFor = (docId: string): PageMark[] =>
    findings.flatMap((finding, index) =>
      [finding.a, finding.b]
        .filter((source) => source.docId === docId && source.box)
        .map((source) => ({
          findingId: finding.id,
          number: index + 1,
          title: shortTitle(finding),
          value: source.value,
          box: source.box!,
          selected: finding.id === selectedId,
        })),
    );
  const involved = new Set(selected ? [selected.a.docId, selected.b.docId] : []);
  const heading = review.caseTitle ?? review.documents.map((doc) => doc.title).join(", ");
  const previous = selectedIndex > 0 ? findings[selectedIndex - 1] : null;
  const next =
    selectedIndex >= 0
      ? (findings[selectedIndex + 1] ?? null)
      : total > 0
        ? findings[0]
        : null;

  const docTabs = (
    <div className="doc-switcher" role="group" aria-label={t.viewer.chooseDocument}>
      {review.documents.map((doc) => (
        <button
          key={doc.id}
          type="button"
          aria-pressed={shownDocId === doc.id}
          onClick={() => setShownDocId(doc.id)}
          title={doc.title}
        >
          {involved.has(doc.id) && <span className="involved-dot" aria-hidden="true" />}
          <span className="doc-tab-title">{doc.title}</span>
          <span className="doc-tab-date">
            {formatDate(doc.docDate) ?? t.review.undated}
            {involved.has(doc.id) && (
              <span className="visually-hidden">, {t.viewer.inThisDifference}</span>
            )}
          </span>
        </button>
      ))}
    </div>
  );

  return (
    <>
      <header className="toolbar no-print">
        <Link href="/" className="toolbar-brand" translate="no" aria-label={t.nav.homeLabel}>
          {t.brand}
        </Link>
        <span className="toolbar-divider" aria-hidden="true" />
        <h1 className="toolbar-title">
          <span className="visually-hidden">{t.review.pageTitle}: </span>
          {heading}
        </h1>
        <div className="toolbar-actions" role="group" aria-label={t.review.actionsLabel}>
          {review.kind === "comparison" && (
            <Link className="tool" href="/compare">
              <Pencil size={18} aria-hidden="true" />
              <span className="tool-label">{t.review.changeDocuments}</span>
            </Link>
          )}
          <button
            type="button"
            className="tool"
            onClick={() => window.print()}
            aria-label={t.review.saveReport}
          >
            <Printer size={18} aria-hidden="true" />
            <span className="tool-label" aria-hidden="true">
              {t.review.saveReportShort}
            </span>
          </button>
          <button
            type="button"
            className="tool"
            onClick={() => void startOver()}
            aria-label={t.review.startOver}
          >
            <RotateCcw size={18} aria-hidden="true" />
            <span className="tool-label" aria-hidden="true">
              {t.review.startOverShort}
            </span>
          </button>
          <Link className="tool" href="/about">
            <Info size={18} aria-hidden="true" />
            <span className="tool-label">{t.nav.about}</span>
          </Link>
        </div>
      </header>

      <main id="main" className="review-main no-print">
        <div className="panel-tabs" role="tablist" aria-label={t.review.pageTitle}>
          {(["document", "differences"] as Panel[]).map((value) => (
            <button
              key={value}
              type="button"
              role="tab"
              id={`tab-${value}`}
              aria-controls={`panel-${value}`}
              aria-selected={panel === value}
              tabIndex={panel === value ? 0 : -1}
              onClick={() => setPanel(value)}
              onKeyDown={(event) => {
                if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
                  const other = value === "document" ? "differences" : "document";
                  setPanel(other);
                  document.getElementById(`tab-${other}`)?.focus();
                }
              }}
            >
              {value === "document" ? t.review.documentsTab : t.review.differencesTab(total)}
            </button>
          ))}
        </div>

        <div
          className="workspace"
          ref={workspaceRef}
          data-panel={panel}
          style={{ "--split": `${split}%` } as CSSProperties}
        >
          <section id="panel-document" className="pane pane-document" aria-labelledby="documents-heading">
            <h2 id="documents-heading" className="visually-hidden">
              {t.review.documentsHeading}
            </h2>
            {review.documents.map((doc) => (
              <div key={doc.id} hidden={doc.id !== shownDocId} className="viewer-slot">
                <DocumentViewer
                  doc={doc}
                  tabs={docTabs}
                  highlight={highlightFor(doc.id)}
                  marks={marksFor(doc.id)}
                  visible={doc.id === shownDocId}
                  onSelectMark={(id) => {
                    const finding = findings.find((item) => item.id === id);
                    if (!finding) return;
                    if (filter !== "all" && statusOf(id) !== filter) setFilter("all");
                    setSelectedId(finding.id);
                    setShownDocId(doc.id);
                    announce(finding);
                    requestAnimationFrame(() =>
                      headerRefs.current
                        .get(finding.id)
                        ?.scrollIntoView({ block: "nearest", behavior: "auto" }),
                    );
                  }}
                />
              </div>
            ))}
            {selected && (
              <div className="back-bar">
                <button
                  type="button"
                  className="button button-primary button-full"
                  onClick={() => {
                    setPanel("differences");
                    focusAfterSelect.current = selected.id;
                    setSelectedId(selected.id);
                    requestAnimationFrame(() => headerRefs.current.get(selected.id)?.focus());
                  }}
                >
                  <ArrowLeft size={20} aria-hidden="true" />
                  {t.review.differenceOf(selectedIndex + 1, total)}
                </button>
              </div>
            )}
          </section>

          <div
            className="divider"
            role="separator"
            tabIndex={0}
            aria-label="Resize the document and differences panels"
            aria-orientation="vertical"
            aria-valuemin={40}
            aria-valuemax={72}
            aria-valuenow={Math.round(split)}
            onKeyDown={(event) => {
              if (event.key === "ArrowLeft") setSplit((value) => Math.max(40, value - 4));
              if (event.key === "ArrowRight") setSplit((value) => Math.min(72, value + 4));
            }}
            onPointerDown={(event) => {
              event.currentTarget.setPointerCapture(event.pointerId);
              resizeAt(event.clientX);
            }}
            onPointerMove={(event) => {
              if (event.buttons) resizeAt(event.clientX);
            }}
          />

          <section
            id="panel-differences"
            className="pane pane-differences"
            aria-labelledby="differences-heading"
          >
            <div className="differences-head">
              <div className="differences-title">
                <h2 id="differences-heading">{t.review.differencesShort}</h2>
                {total > 0 && (
                  <p className="progress-text">{t.review.progress(counts.done, total)}</p>
                )}
                {total > 0 && (
                  <div className="step-nav" role="group" aria-label={t.review.reviewNav}>
                    <button
                      type="button"
                      className="icon-button"
                      disabled={!previous}
                      onClick={() => previous && select(previous, { focus: true })}
                      aria-label={t.review.previous}
                      title={t.review.previous}
                    >
                      <ChevronLeft size={20} aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      className="icon-button"
                      disabled={!next}
                      onClick={() => next && select(next, { focus: true })}
                      aria-label={t.review.next}
                      title={t.review.next}
                    >
                      <ChevronRight size={20} aria-hidden="true" />
                    </button>
                  </div>
                )}
              </div>
              {total > 0 && (
                <>
                  <div className="progress" aria-hidden="true">
                    <span style={{ width: `${(counts.done / total) * 100}%` }} />
                  </div>
                  <div className="filter" role="group" aria-label={t.review.filterLabel}>
                    {FILTERS.map((value) => (
                      <button
                        key={value}
                        type="button"
                        aria-pressed={filter === value}
                        onClick={() => setFilter(value)}
                      >
                        {t.review.filters[value]}
                        <span className="filter-count">{counts[value]}</span>
                      </button>
                    ))}
                  </div>
                </>
              )}
            </div>
            <p className="visually-hidden" aria-live="polite">
              {announcement}
            </p>

            {(review.kind === "example" || review.mock) && (
              <p className="example-note" role="note">
                <FlaskConical size={18} aria-hidden="true" />
                {review.kind === "example" ? t.examples.banner : t.prototype.mockResultBanner}
              </p>
            )}

            {allDone && (
              <div className="callout callout-success finish" role="status">
                <CircleCheck size={24} aria-hidden="true" />
                <div>
                  <h3>{t.review.allDoneTitle(total)}</h3>
                  <p>{t.review.allDoneBody}</p>
                  <div className="button-row">
                    <button
                      type="button"
                      className="button button-primary"
                      onClick={() => window.print()}
                    >
                      <Printer size={18} aria-hidden="true" /> {t.review.saveReport}
                    </button>
                    <button
                      type="button"
                      className="button button-secondary"
                      onClick={() => void startOver()}
                    >
                      {t.review.startOver}
                    </button>
                  </div>
                </div>
              </div>
            )}

            {total === 0 ? (
              <div className="callout callout-success" role="status">
                <CircleCheck size={24} aria-hidden="true" />
                <div>
                  <h3>{t.review.noDifferencesTitle}</h3>
                  <p>{t.review.noDifferencesBody}</p>
                </div>
              </div>
            ) : visible.length === 0 ? (
              <p className="muted filter-empty">{t.review.filterEmpty}</p>
            ) : (
              <ol className="finding-list">
                {visible.map((finding) => {
                  const index = findings.indexOf(finding);
                  return (
                    <FindingCard
                      key={finding.id}
                      finding={finding}
                      number={index + 1}
                      total={total}
                      expanded={finding.id === selectedId}
                      status={statusOf(finding.id)}
                      note={notes[finding.id] ?? ""}
                      documents={review.documents}
                      shownDocId={shownDocId}
                      isLast={index === total - 1}
                      registerHeader={(element) => {
                        if (element) headerRefs.current.set(finding.id, element);
                        else headerRefs.current.delete(finding.id);
                      }}
                      onSelect={() => toggle(finding)}
                      onShowSource={showSource}
                      onStatus={(value) => session.setStatus(finding.id, value)}
                      onNote={(value) => session.setNote(finding.id, value)}
                      onDoneAndNext={() => doneAndNext(finding)}
                    />
                  );
                })}
              </ol>
            )}

            <div className="more-sections">
              {review.matches.length > 0 && (
                <details className="disclosure">
                  <summary>{t.review.matchesHeading(review.matches.length)}</summary>
                  <p className="muted">{t.review.matchesLead}</p>
                  <ul className="match-list">
                    {review.matches.map((match) => (
                      <li key={match.id}>
                        <span className="match-title">{shortTitle(match)}</span>
                        <span className="muted">
                          “{match.a.value}” and “{match.b.value}”
                        </span>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
              <details className="disclosure">
                <summary>{t.review.aboutComparison}</summary>
                {review.timeline.length > 1 && (
                  <>
                    <h4>{t.review.timelineHeading}</h4>
                    <ol className="timeline-list">
                      {review.timeline.map((node) => (
                        <li key={node.docId}>
                          <span>{node.title}</span>
                          <span className="muted">
                            {formatDate(node.docDate) ?? t.review.undated}
                          </span>
                        </li>
                      ))}
                    </ol>
                  </>
                )}
                <h4>{t.review.summaryFromService}</h4>
                <p>{review.summary}</p>
                <p className="muted" translate="no">
                  {t.review.readingMode(review.modes.ocr, review.modes.model)}
                </p>
              </details>
            </div>
          </section>
        </div>
      </main>

      <PrintReport review={review} statuses={statuses} notes={notes} />
    </>
  );
}
