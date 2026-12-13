"use client";

/* Local image previews are intentional: scans are not sent to a third party. */
/* eslint-disable @next/next/no-img-element */
import { useEffect, useRef, useState, type CSSProperties } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronDown,
  FileImage,
  FlaskConical,
  LoaderCircle,
  Plus,
  Printer,
  RotateCcw,
  ShieldCheck,
  Trash2,
  Upload,
} from "lucide-react";
import {
  category,
  fields,
  validDate,
  type Result,
  type Upload as UploadType,
} from "../../lib/api";
import {
  comparisonService,
  fictionalExampleService,
} from "../../lib/comparison-service";
import { useSession } from "./SessionProvider";
import Viewer from "./DocumentViewer";

const date = (value?: string) => {
  if (!value || !validDate(value)) return "Issue date not provided";
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-US", {
    month: "long",
    day: "numeric",
    year: "numeric",
  });
};

const nextStep = (field: string) => {
  if (field === "DOB")
    return "Check whether either record says that the birth date was estimated.";
  if (field === "CHILD_NAME")
    return "Compare the name with another available record or spelling.";
  if (field === "ORIGIN_STATUS" || field === "PARENT_NAME")
    return "Compare the family information with another available record.";
  return "Write down the question you would like to ask the record provider.";
};

function findingTitle(result: Result, index: number) {
  const finding = result.discrepancies[index];
  if (!finding)
    return "No differences were flagged in the information checked.";
  const label = fields[finding.field] ?? finding.field;
  const missing =
    !finding.source_a.value.trim() || !finding.source_b.value.trim();
  if (missing) return `${label}: information missing`;
  if (finding.category === "TEXT_NEEDS_CHECKING") return "Text needs checking";
  if (finding.field === "DOB") return "Birth dates are different";
  if (finding.field === "CHILD_NAME") return "Names are different";
  if (finding.field === "ORIGIN_STATUS")
    return "Family backgrounds are different";
  return `${label} differs`;
}

function excerptForSource(
  doc: Result["documents"][number] | undefined,
  box: Result["discrepancies"][number]["source_a"]["bbox"],
) {
  if (!doc) return "";
  const blocks = doc.ocr_blocks;
  if (!box)
    return blocks
      .slice(0, 3)
      .map((block) => block.text)
      .join(" ");
  return blocks
    .filter((block) => {
      if (!block.bbox) return false;
      const overlapsX =
        block.bbox.x < box.x + box.w && block.bbox.x + block.bbox.w > box.x;
      const overlapsY =
        block.bbox.y < box.y + box.h && block.bbox.y + block.bbox.h > box.y;
      return overlapsX && overlapsY;
    })
    .map((block) => block.text)
    .join(" ");
}

export default function Workspace({
  analysis = false,
}: {
  analysis?: boolean;
}) {
  const { uploads, setUploads, result, setResult, urls } = useSession();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(0);
  const [viewerDocId, setViewerDocId] = useState<string | null>(
    () =>
      result?.discrepancies[0]?.source_a.doc_id ??
      result?.documents[0]?.doc_id ??
      null,
  );
  const [mobilePanel, setMobilePanel] = useState<"documents" | "differences">(
    "differences",
  );
  const [split, setSplit] = useState(60);
  const [dragging, setDragging] = useState(false);
  const [showAll, setShowAll] = useState(false);
  const [reviewed, setReviewed] = useState<Set<number>>(new Set());
  const [notes, setNotes] = useState<Record<number, string>>({});
  const input = useRef<HTMLInputElement>(null);
  const workspaceRef = useRef<HTMLDivElement>(null);
  const abort = useRef<AbortController | null>(null);
  const active = result?.discrepancies[selected];
  const sourceA = result?.documents.find(
    (doc) => doc.doc_id === active?.source_a.doc_id,
  );
  const sourceB = result?.documents.find(
    (doc) => doc.doc_id === active?.source_b.doc_id,
  );
  const selectedDocument = result?.documents.find(
    (doc) => doc.doc_id === viewerDocId,
  );
  const documentToShow = selectedDocument ?? sourceA ?? result?.documents[0];
  const sourceBox =
    active && documentToShow?.doc_id === active.source_a.doc_id
      ? active.source_a.bbox
      : active && documentToShow?.doc_id === active.source_b.doc_id
        ? active.source_b.bbox
        : null;

  useEffect(
    () => () => {
      abort.current?.abort();
    },
    [],
  );

  function clearSession() {
    abort.current?.abort();
    urls.current.forEach((url) => URL.revokeObjectURL(url));
    urls.current.clear();
    setUploads([]);
    setResult(null);
    setError("");
    setBusy(false);
    setSelected(0);
    setViewerDocId(null);
    setReviewed(new Set());
    setNotes({});
  }

  function startOver() {
    if (
      (uploads.length || result) &&
      !window.confirm(
        "Start over and clear this review? Your documents and notes in this session will be removed.",
      )
    )
      return;
    clearSession();
    router.push("/#upload");
  }

  function add(files: FileList | File[]) {
    const additions: UploadType[] = [];
    let rejected = false;
    for (const file of Array.from(files)) {
      if (!["image/png", "image/jpeg"].includes(file.type)) {
        rejected = true;
        continue;
      }
      const url = URL.createObjectURL(file);
      urls.current.add(url);
      additions.push({
        id: crypto.randomUUID(),
        file,
        url,
        title: file.name.replace(/\.[^.]+$/, ""),
        date: "",
        filename: file.name,
      });
    }
    setUploads((current) => [...current, ...additions]);
    if (additions.length) setResult(null);
    setError(
      rejected ? "We could not add some files. Choose PNG or JPEG images." : "",
    );
  }

  async function compareRecords() {
    if (uploads.length < 2) {
      setError("Add at least two documents to compare.");
      return;
    }
    if (uploads.some((upload) => !upload.title.trim())) {
      setError("Add a name for each document before comparing.");
      return;
    }
    if (!comparisonService.available) {
      setError(
        "Comparison is not connected yet. Your documents have not been analyzed. You can try the fictional example while the service is being connected.",
      );
      return;
    }
    setError("");
    setBusy(true);
    const controller = new AbortController();
    abort.current = controller;
    try {
      const nextResult = await comparisonService.compare(
        uploads,
        controller.signal,
      );
      if (controller.signal.aborted || abort.current !== controller) return;
      setResult(nextResult);
      setSelected(0);
      setViewerDocId(
        nextResult.discrepancies[0]?.source_a.doc_id ??
          nextResult.documents[0]?.doc_id ??
          null,
      );
      setReviewed(new Set());
      setNotes({});
      router.push("/analysis");
    } catch (reason) {
      if (!controller.signal.aborted) {
        setError(
          reason instanceof TypeError
            ? "We could not reach the comparison service. Your documents are still here. Try again or go back to your documents."
            : reason instanceof Error
              ? reason.message
              : "We could not compare these records. Your documents are still here. Please try again.",
        );
      }
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  function tryExample() {
    if (
      uploads.length > 0 &&
      !window.confirm(
        "Replace the documents in this session with a fictional example? Your uploaded documents and edits will be removed.",
      )
    )
      return;
    clearSession();
    const example = fictionalExampleService.getExample();
    setUploads(example.uploads);
    setResult(example.result);
    setSelected(0);
    setViewerDocId(
      example.result.discrepancies[0]?.source_a.doc_id ??
        example.result.documents[0]?.doc_id ??
        null,
    );
    setMobilePanel("differences");
    router.push("/analysis");
  }

  function chooseFinding(index: number) {
    setSelected(index);
    setViewerDocId(result?.discrepancies[index]?.source_a.doc_id ?? null);
    setMobilePanel("differences");
  }

  function openSource(docId: string) {
    setViewerDocId(docId);
    setMobilePanel("documents");
  }

  function resizeAt(clientX: number) {
    const bounds = workspaceRef.current?.getBoundingClientRect();
    if (!bounds) return;
    setSplit(
      Math.max(
        42,
        Math.min(72, ((clientX - bounds.left) / bounds.width) * 100),
      ),
    );
  }

  const uploadScreen = (
    <div className="simple-upload-layout">
      <section
        className="simple-upload-panel"
        aria-labelledby="add-documents-title"
      >
        <nav className="simple-steps" aria-label="Comparison steps">
          <ol>
            <li aria-current="step">1. Add documents</li>
            <li aria-hidden="true">→</li>
            <li>2. Compare records</li>
            <li aria-hidden="true">→</li>
            <li>3. Review differences</li>
          </ol>
        </nav>
        <header className="simple-upload-heading">
          <div>
            <h1 id="add-documents-title" tabIndex={-1}>
              Add documents
            </h1>
            <p>Add your adoption records to check for differences.</p>
          </div>
          <span className="simple-count">{uploads.length} added</span>
        </header>
        <input
          ref={input}
          type="file"
          multiple
          accept="image/png,image/jpeg"
          hidden
          onChange={(event) => {
            if (event.target.files) add(event.target.files);
            event.target.value = "";
          }}
        />
        <div
          className={`simple-dropzone ${dragging ? "is-dragging" : ""}`}
          onDragOver={(event) => {
            event.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault();
            setDragging(false);
            add(event.dataTransfer.files);
          }}
        >
          <Upload size={26} aria-hidden="true" />
          <strong>Drop document images here</strong>
          <span>PNG or JPEG · two or more records</span>
          <button
            className="simple-secondary"
            onClick={() => input.current?.click()}
          >
            <Plus size={18} /> Add documents
          </button>
        </div>
        <p className="issue-date-help">
          When was this document issued? Leave blank if you are unsure.
        </p>
        <div className="simple-document-list" aria-label="Added documents">
          {uploads.map((upload) => (
            <article className="simple-document-row" key={upload.id}>
              <img
                src={upload.url}
                alt={`Thumbnail of ${upload.title || upload.filename}`}
              />
              <div className="simple-document-fields">
                <label>
                  Document name
                  <input
                    value={upload.title}
                    onChange={(event) => {
                      setResult(null);
                      setUploads((items) =>
                        items.map((item) =>
                          item.id === upload.id
                            ? { ...item, title: event.target.value }
                            : item,
                        ),
                      );
                    }}
                  />
                </label>
                <label>
                  Issue date <span>(optional)</span>
                  <input
                    type="date"
                    aria-label={`Issue date for ${upload.title || upload.filename}, optional`}
                    value={upload.date}
                    onChange={(event) => {
                      setResult(null);
                      setUploads((items) =>
                        items.map((item) =>
                          item.id === upload.id
                            ? { ...item, date: event.target.value }
                            : item,
                        ),
                      );
                    }}
                  />
                </label>
              </div>
              <button
                className="remove-document"
                onClick={() => {
                  setResult(null);
                  URL.revokeObjectURL(upload.url);
                  urls.current.delete(upload.url);
                  setUploads((items) =>
                    items.filter((item) => item.id !== upload.id),
                  );
                }}
              >
                <Trash2 size={17} /> Remove document
              </button>
            </article>
          ))}
        </div>
        {error && (
          <div className="simple-error" role="alert">
            <strong>We couldn’t start the comparison.</strong>
            <p>{error}</p>
            <div>
              {comparisonService.available && (
                <button className="simple-secondary" onClick={compareRecords}>
                  Try again
                </button>
              )}
              <button
                className="simple-text-button"
                onClick={() => {
                  setError("");
                  document.getElementById("add-documents-title")?.focus();
                }}
              >
                Back to documents
              </button>
              {!comparisonService.available && (
                <button className="simple-text-button" onClick={tryExample}>
                  Try the fictional example
                </button>
              )}
            </div>
          </div>
        )}
        <div className="simple-upload-actions">
          <span role="status">
            {uploads.length < 2
              ? "Add at least two documents to continue."
              : "You can leave an unknown issue date blank."}
          </span>
          <button
            className="simple-primary"
            disabled={busy}
            onClick={compareRecords}
          >
            Compare records <ArrowRight size={19} />
          </button>
        </div>
      </section>
      <aside className="simple-upload-aside">
        <div className="example-note-card">
          <span className="fictional-label">
            <FlaskConical size={16} /> Fictional example
          </span>
          <h2>See how a review works.</h2>
          <p>
            Explore two made-up records and see how a difference connects to its
            original passage.
          </p>
          <button className="simple-secondary" onClick={tryExample}>
            Try an example <ArrowRight size={18} />
          </button>
          <small>No personal documents needed.</small>
        </div>
        <div className="privacy-note">
          <ShieldCheck size={22} />
          <p>
            Your images stay in this browser session until you clear or leave
            it. A real comparison sends images to the connected service.
          </p>
        </div>
        <p className="review-note">
          A difference is a reason to review. It does not show which record is
          correct.
        </p>
      </aside>
    </div>
  );

  if (analysis && result) {
    const total = result.discrepancies.length;
    return (
      <>
        <header className="workspace-topbar no-print">
          <Link href="/" className="landing-brand" aria-label="The Discretion home">
            The Discretion<span>✦</span>
          </Link>
          <div className="workspace-project-title">
            <span>
              STEP 3 · {result.demo ? "FICTIONAL EXAMPLE" : "RECORD REVIEW"}
            </span>
            <strong>
              {result.documents[0]?.title ?? "Adoption record comparison"}
            </strong>
          </div>
          <div className="workspace-topbar-actions">
            <Link className="workspace-action" href="/#upload">
              <Plus size={17} /> Add documents
            </Link>
            <button className="workspace-action" onClick={() => window.print()}>
              <Printer size={17} /> Save report
            </button>
            <button className="workspace-action" onClick={startOver}>
              <RotateCcw size={17} /> Start over
            </button>
          </div>
        </header>
        {result.demo && (
          <div className="example-session-banner no-print">
            <FlaskConical size={17} /> Fictional example — these records and
            differences are made up.
          </div>
        )}
        <main className="review-shell" aria-label="Record comparison review">
          <div
            className="mobile-review-tabs no-print"
            role="tablist"
            aria-label="Review panels"
          >
            <button
              role="tab"
              id="tab-differences"
              aria-controls="panel-differences"
              aria-selected={mobilePanel === "differences"}
              onClick={() => setMobilePanel("differences")}
            >
              Differences{total ? ` (${total})` : ""}
            </button>
            <button
              role="tab"
              id="tab-documents"
              aria-controls="panel-documents"
              aria-selected={mobilePanel === "documents"}
              onClick={() => setMobilePanel("documents")}
            >
              Documents
            </button>
          </div>
          <div
            className="review-workspace"
            ref={workspaceRef}
            style={{ "--documents-width": `${split}%` } as CSSProperties}
          >
            <section
              id="panel-documents"
              role="tabpanel"
              tabIndex={0}
              className={`documents-panel ${mobilePanel === "documents" ? "mobile-active" : ""}`}
              aria-labelledby="tab-documents"
            >
              <div className="panel-titlebar">
                <h1 id="original-documents-heading">Original documents</h1>
                <span>
                  {result.documents.length}{" "}
                  {result.documents.length === 1 ? "document" : "documents"}
                </span>
              </div>
              {total > 0 && (
                <div
                  className="record-switcher"
                  role="group"
                  aria-label="Switch between source records"
                >
                  {sourceA && (
                    <button
                      aria-pressed={viewerDocId === sourceA.doc_id}
                      onClick={() => setViewerDocId(sourceA.doc_id)}
                    >
                      First record <span>{sourceA.title}</span>
                    </button>
                  )}
                  {sourceB && (
                    <button
                      aria-pressed={viewerDocId === sourceB.doc_id}
                      onClick={() => setViewerDocId(sourceB.doc_id)}
                    >
                      Other record <span>{sourceB.title}</span>
                    </button>
                  )}
                </div>
              )}
              <label
                className="document-select-label"
                htmlFor="document-select"
              >
                Choose a document
              </label>
              <select
                id="document-select"
                className="document-select"
                value={documentToShow?.doc_id ?? ""}
                onChange={(event) => setViewerDocId(event.target.value)}
              >
                {result.documents.map((doc) => (
                  <option key={doc.doc_id} value={doc.doc_id}>
                    {doc.title}
                  </option>
                ))}
              </select>
              {documentToShow ? (
                <div className="document-viewer-stack">
                  {result.documents.map((doc) => {
                    const box =
                      doc.doc_id === active?.source_a.doc_id
                        ? active.source_a.bbox
                        : doc.doc_id === active?.source_b.doc_id
                          ? active.source_b.bbox
                          : null;
                    return (
                      <div
                        className="document-instance"
                        key={doc.doc_id}
                        hidden={documentToShow.doc_id !== doc.doc_id}
                      >
                        <Viewer
                          doc={doc}
                          box={box}
                          visible={documentToShow.doc_id === doc.doc_id}
                        />
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="empty-state">
                  No original document is available.
                </p>
              )}
              {mobilePanel === "documents" && (
                <button
                  className="back-to-difference"
                  onClick={() => setMobilePanel("differences")}
                >
                  <ArrowLeft size={18} /> Back to difference
                </button>
              )}
            </section>
            <div
              className="workspace-divider no-print"
              role="separator"
              tabIndex={0}
              aria-label="Resize documents and differences panels"
              aria-orientation="vertical"
              aria-valuemin={42}
              aria-valuemax={72}
              aria-valuenow={Math.round(split)}
              onKeyDown={(event) => {
                if (event.key === "ArrowLeft")
                  setSplit((value) => Math.max(42, value - 3));
                if (event.key === "ArrowRight")
                  setSplit((value) => Math.min(72, value + 3));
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
              role="tabpanel"
              tabIndex={0}
              className={`differences-panel ${mobilePanel === "differences" ? "mobile-active" : ""}`}
              aria-labelledby="tab-differences"
            >
              <div className="panel-titlebar">
                <h1 id="differences-heading">Differences to review</h1>
                {total > 0 && (
                  <button
                    className="view-all-toggle"
                    aria-expanded={showAll}
                    onClick={() => setShowAll((value) => !value)}
                  >
                    {showAll ? "Hide all" : "View all differences"}{" "}
                    <ChevronDown size={17} />
                  </button>
                )}
              </div>
              {total === 0 ? (
                <div className="empty-findings">
                  <Check size={24} />
                  <h2>
                    No differences were flagged in the information checked.
                  </h2>
                  <p>
                    This means no differences were returned for the fields
                    checked. You may still wish to read both original documents.
                  </p>
                </div>
              ) : active ? (
                <>
                  {showAll && (
                    <div
                      className="all-differences"
                      aria-label="All differences"
                    >
                      {result.discrepancies.map((finding, index) => (
                        <button
                          key={index}
                          aria-current={selected === index ? "true" : undefined}
                          onClick={() => chooseFinding(index)}
                        >
                          <span>Difference {index + 1}</span>
                          <strong>{findingTitle(result, index)}</strong>
                          <ArrowRight size={17} />
                        </button>
                      ))}
                    </div>
                  )}
                  <article className="finding-detail" aria-live="polite">
                    <div className="finding-position">
                      Difference {selected + 1} of {total}{" "}
                      <span className="review-status">
                        {reviewed.has(selected) ? "Reviewed" : "Needs review"}
                      </span>
                    </div>
                    <h2>{findingTitle(result, selected)}</h2>
                    <p className="neutral-finding">
                      {!active.source_a.value.trim() ||
                      !active.source_b.value.trim()
                        ? "One or both records do not include this information. An absent detail is not automatically a conflict."
                        : active.category === "TEXT_NEEDS_CHECKING"
                          ? "The text read from the scan may need checking against the original."
                          : "These records contain different information."}
                    </p>
                    <div className="finding-values">
                      {[active.source_a, active.source_b].map(
                        (source, index) => {
                          const doc = result.documents.find(
                            (item) => item.doc_id === source.doc_id,
                          );
                          return (
                            <section
                              className="finding-value"
                              key={`${source.doc_id}-${index}`}
                            >
                              <div>
                                <span>
                                  {index === 0
                                    ? "First record"
                                    : "Other record"}
                                </span>
                                <strong>
                                  {doc?.title ?? "Source document"}
                                </strong>
                              </div>
                              <p>{source.value || "No information recorded"}</p>
                              <small>{date(doc?.doc_date)}</small>
                              <button
                                className="show-source"
                                onClick={() => openSource(source.doc_id)}
                              >
                                <FileImage size={18} /> Show in document
                              </button>
                            </section>
                          );
                        },
                      )}
                    </div>
                    <div className="suggested-next-step">
                      <strong>Suggested next step</strong>
                      <small>General review guidance</small>
                      <p>{nextStep(active.field)}</p>
                    </div>
                    <details className="finding-more-details">
                      <summary>More details</summary>
                      <p>{active.explanation}</p>
                      <p>Finding type: {category(active.category)}</p>
                      {!sourceBox && (
                        <p>
                          We could not highlight the exact location. Please
                          check this document.
                        </p>
                      )}
                    </details>
                    <label className="note-label" htmlFor="review-note">
                      Your note <span>(optional)</span>
                    </label>
                    <textarea
                      id="review-note"
                      value={notes[selected] ?? ""}
                      onChange={(event) =>
                        setNotes((current) => ({
                          ...current,
                          [selected]: event.target.value,
                        }))
                      }
                      rows={3}
                      placeholder="Write a question or note for your review"
                    />
                    <label className="mark-reviewed">
                      <input
                        type="checkbox"
                        checked={reviewed.has(selected)}
                        onChange={(event) =>
                          setReviewed((current) => {
                            const next = new Set(current);
                            if (event.target.checked) next.add(selected);
                            else next.delete(selected);
                            return next;
                          })
                        }
                      />{" "}
                      Mark as reviewed
                    </label>
                    <p className="reviewed-explanation">
                      Reviewed means you have looked at this difference. It does
                      not confirm either record.
                    </p>
                    <div className="finding-navigation">
                      <button
                        disabled={selected === 0}
                        onClick={() => chooseFinding(selected - 1)}
                      >
                        <ArrowLeft size={18} /> Previous difference
                      </button>
                      <button
                        disabled={selected === total - 1}
                        onClick={() => chooseFinding(selected + 1)}
                      >
                        Next difference <ArrowRight size={18} />
                      </button>
                    </div>
                  </article>
                </>
              ) : null}
              <p className="review-note">
                Differences need review. They do not establish which record is
                correct.
              </p>
            </section>
          </div>
          <section className="print-report">
            <h1>The Discretion — Difference review</h1>
            {result.demo && (
              <p className="print-fictional">
                Fictional example. These records and findings are made up.
              </p>
            )}
            <p className="print-save-instruction">
              To save a PDF, choose “Save as PDF” in your browser’s print
              window.
            </p>
            <h2>Documents</h2>
            {result.documents.map((doc) => (
              <p key={doc.doc_id}>
                <strong>{doc.title}</strong> ·{" "}
                {doc.doc_date ? date(doc.doc_date) : "Issue date not provided"}
              </p>
            ))}
            <h2>Differences to review ({total})</h2>
            {!total && (
              <p>No differences were flagged in the information checked.</p>
            )}
            {result.discrepancies.map((finding, index) => (
              <article key={index}>
                <h3>{findingTitle(result, index)}</h3>
                {[finding.source_a, finding.source_b].map(
                  (source, sourceIndex) => {
                    const doc = result.documents.find(
                      (item) => item.doc_id === source.doc_id,
                    );
                    const text = excerptForSource(doc, source.bbox);
                    return (
                      <p key={sourceIndex}>
                        <strong>
                          {source.value || "No information recorded"}
                        </strong>
                        <br />
                        {doc?.title ?? "Source document"} ·{" "}
                        {doc?.doc_date
                          ? date(doc.doc_date)
                          : "Issue date not provided"}
                        {` · ${doc?.doc_id ?? source.doc_id}`}
                        {text ? (
                          <>
                            <br />
                            {source.bbox
                              ? "Text from the selected passage"
                              : "Other extracted text; exact location not identified"}
                            : “{text}”
                          </>
                        ) : (
                          " · Source text unavailable"
                        )}
                      </p>
                    );
                  },
                )}
                <p>Suggested next step: {nextStep(finding.field)}</p>
                <p>Reviewed: {reviewed.has(index) ? "Yes" : "No"}</p>
                {notes[index] && <p>Your note: {notes[index]}</p>}
              </article>
            ))}
            <p>
              These differences require review. They do not establish which
              record is correct.
            </p>
          </section>
        </main>
      </>
    );
  }

  if (busy) {
    return (
      <main
        className={analysis ? "simple-analysis-setup" : "comparison-home-state"}
      >
        <section className="comparison-state" aria-live="polite">
          <p className="comparison-step">STEP 2 · COMPARE RECORDS</p>
          <LoaderCircle className="spin" size={36} />
          <h1>Comparing your records…</h1>
          <p>We are checking names, dates, and family information.</p>
          <button
            className="simple-secondary"
            onClick={() => {
              abort.current?.abort();
              setBusy(false);
            }}
          >
            Back to documents
          </button>
        </section>
      </main>
    );
  }

  if (analysis) {
    return (
      <>
        <header className="workspace-topbar no-print">
          <Link href="/" className="landing-brand" aria-label="The Discretion home">
            The Discretion<span>✦</span>
          </Link>
          <div className="workspace-project-title">
            <span>RECORD REVIEW</span>
            <strong>STEP 1 · Add documents</strong>
          </div>
          <div className="workspace-topbar-actions">
            <Link className="workspace-action" href="/#upload">
              <ArrowLeft size={17} /> Home
            </Link>
          </div>
        </header>
        <main className="simple-analysis-setup">{uploadScreen}</main>
      </>
    );
  }
  return <main className="upload-embedded">{uploadScreen}</main>;
}
