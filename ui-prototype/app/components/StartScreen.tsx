"use client";
/* eslint-disable @next/next/no-img-element -- local object-URL previews never leave the browser */
import {
  useCallback,
  useEffect,
  useId,
  useRef,
  useState,
  useSyncExternalStore,
  type DragEvent,
  type HTMLAttributes,
} from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  ArrowRight,
  Check,
  CircleAlert,
  FileImage,
  Info,
  LoaderCircle,
  Plus,
  RefreshCw,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import {
  ACCEPT_ATTRIBUTE,
  ACCEPTED_TYPES,
  ComparisonError,
  DOC_TYPES,
  MAX_FILE_BYTES,
  MAX_FILES,
  MIN_FILES,
  isAbort,
  validDate,
  type DocType,
  type ExampleSummary,
  type Upload,
} from "../../lib/data/contract";
import {
  comparisonService,
  offlineExampleService,
} from "../../lib/data/source";
import {
  MOCK_SCENARIOS,
  mockScenario,
  type MockScenario,
} from "../../lib/data/mock-source";
import { t } from "../../lib/i18n";
import { useSession } from "./SessionProvider";
import { useConfirm } from "./ConfirmProvider";
import ErrorPanel from "./ErrorPanel";

const IS_MOCK = comparisonService.mode === "mock";

const MAX_MB = Math.round(MAX_FILE_BYTES / 1024 / 1024);
const EXTENSION_TYPES: Record<string, string> = {
  png: "image/png",
  jpg: "image/jpeg",
  jpeg: "image/jpeg",
  tif: "image/tiff",
  tiff: "image/tiff",
  webp: "image/webp",
};

/** Browsers sometimes leave `type` empty (TIFF on some systems); fall back to the extension. */
function detectType(file: File) {
  if ((ACCEPTED_TYPES as readonly string[]).includes(file.type)) return file.type;
  const extension = file.name.split(".").pop()?.toLowerCase() ?? "";
  return file.type ? null : (EXTENSION_TYPES[extension] ?? null);
}

type Health =
  | { state: "checking" }
  | { state: "not-configured" }
  | { state: "unreachable" }
  | { state: "no-ocr"; examples: number }
  | { state: "ready"; examples: number };

function useServiceHealth() {
  const [health, setHealth] = useState<Health>(() =>
    comparisonService.configured ? { state: "checking" } : { state: "not-configured" },
  );
  const [attempt, setAttempt] = useState(0);
  // In the prototype, the chosen mock scenario also drives the service notice.
  const scenario = useSyncExternalStore(
    mockScenario.subscribe,
    mockScenario.get,
    mockScenario.get,
  );
  useEffect(() => {
    if (!comparisonService.configured) return;
    const controller = new AbortController();
    comparisonService
      .health(controller.signal)
      .then((result) =>
        setHealth(
          result.canReadScans
            ? { state: "ready", examples: result.exampleCount }
            : { state: "no-ocr", examples: result.exampleCount },
        ),
      )
      .catch((error) => {
        if (!isAbort(error)) setHealth({ state: "unreachable" });
      });
    return () => controller.abort();
  }, [attempt, scenario]);
  const recheck = useCallback(() => {
    setHealth({ state: "checking" });
    setAttempt((value) => value + 1);
  }, []);
  return { health, recheck };
}

type RowErrors = Record<string, string[]>;

export default function StartScreen() {
  const router = useRouter();
  const confirm = useConfirm();
  const session = useSession();
  const { uploads, setUploads, review, work } = session;
  const { health, recheck } = useServiceHealth();
  const [examples, setExamples] = useState<ExampleSummary[]>([]);
  const [busy, setBusy] = useState<null | "compare" | string>(null);
  const [error, setError] = useState<ComparisonError | null>(null);
  const [notices, setNotices] = useState<string[]>([]);
  const [rowErrors, setRowErrors] = useState<RowErrors>({});
  const [formErrors, setFormErrors] = useState<string[]>([]);
  const [dragTarget, setDragTarget] = useState<string | null>(null);
  // Set when someone fills the second slot first, so their picture stays on the right.
  const [leadingGap, setLeadingGap] = useState(false);
  const [noPreview, setNoPreview] = useState<Set<string>>(new Set());
  const fileInput = useRef<HTMLInputElement>(null);
  /** Where the next chosen pictures go: inserted at a position, or replacing one record. */
  const pickTarget = useRef<{ at: number; slot: number } | { replace: Upload }>({ at: 0, slot: 0 });
  const abort = useRef<AbortController | null>(null);
  const errorRef = useRef<HTMLDivElement>(null);
  const comparingRef = useRef<HTMLHeadingElement>(null);
  const formSummaryRef = useRef<HTMLDivElement>(null);

  const exampleCount =
    health.state === "ready" || health.state === "no-ocr" ? health.examples : 0;
  useEffect(() => {
    if (!exampleCount) return;
    const controller = new AbortController();
    comparisonService
      .listExamples(controller.signal)
      .then(setExamples)
      .catch(() => setExamples([]));
    return () => controller.abort();
  }, [exampleCount]);

  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => {
    if (error) errorRef.current?.focus();
  }, [error]);
  useEffect(() => {
    if (busy === "compare") comparingRef.current?.focus();
  }, [busy]);

  /** Changing documents invalidates an existing review; ask first if work would be lost. */
  async function allowDocumentChange() {
    if (!review) return true;
    if (
      work.any &&
      !(await confirm({
        title: t.confirm.changeTitle,
        body: `${t.confirm.changeBody} ${t.confirm.discardBody(work.marks, work.notes)}`,
        confirmLabel: t.confirm.changeConfirm,
        cancelLabel: t.confirm.keep,
      }))
    )
      return false;
    session.closeReview();
    return true;
  }

  /** Check each picture and turn it into an upload; problems become plain notices. */
  function prepare(list: File[], space: number) {
    let room = space;
    const messages: string[] = [];
    const additions: Upload[] = [];
    for (const file of list) {
      const mimeType = detectType(file);
      if (!mimeType) {
        messages.push(t.upload.errors.type(file.name));
        continue;
      }
      if (file.size > MAX_FILE_BYTES) {
        messages.push(t.upload.errors.size(file.name, MAX_MB));
        continue;
      }
      if (room <= 0) {
        messages.push(t.upload.errors.tooMany(MAX_FILES));
        break;
      }
      room -= 1;
      const url = URL.createObjectURL(file);
      session.trackUrl(url);
      additions.push({
        id: crypto.randomUUID(),
        file,
        url,
        title: file.name.replace(/\.[^.]+$/, ""),
        date: "",
        docType: "OTHER",
        filename: file.name,
        mimeType,
      });
    }
    return { messages, additions };
  }

  /**
   * Add pictures from a slot. `slot` is the on-screen position; `at` is where they
   * go in the list (the two differ only while the first slot is still empty).
   */
  async function addFiles(files: FileList | File[], target = { at: uploads.length, slot: uploads.length }) {
    const list = Array.from(files);
    if (!list.length || !(await allowDocumentChange())) return;
    const { messages, additions } = prepare(list, MAX_FILES - uploads.length);
    setNotices(messages);
    setError(null);
    if (!additions.length) return;
    setUploads((current) => {
      const at = Math.min(target.at, current.length);
      return [...current.slice(0, at), ...additions, ...current.slice(at)];
    });
    if (uploads.length === 0 && target.slot === 1 && additions.length === 1) setLeadingGap(true);
    else if (target.at === 0) setLeadingGap(false);
  }

  /** Swap the picture for one record, keeping the name and date someone typed. */
  async function replaceFile(upload: Upload, files: FileList | File[]) {
    const [file, ...rest] = Array.from(files);
    if (!file || !(await allowDocumentChange())) return;
    const { messages, additions } = prepare([file], 1);
    const [next] = additions;
    if (next) {
      const typedName = upload.title !== upload.filename.replace(/\.[^.]+$/, "");
      session.releaseUrl(upload.url);
      setUploads((current) =>
        current.map((item) =>
          item.id === upload.id
            ? {
                ...next,
                id: upload.id,
                title: typedName ? upload.title : next.title,
                date: upload.date,
                docType: upload.docType,
              }
            : item,
        ),
      );
      setNoPreview((current) => {
        const copy = new Set(current);
        copy.delete(upload.id);
        return copy;
      });
      setRowErrors((current) => ({ ...current, [upload.id]: [] }));
    }
    setNotices(messages);
    setError(null);
    if (rest.length) await addFiles(rest);
  }

  function choose(target: { at: number; slot: number } | { replace: Upload }) {
    pickTarget.current = target;
    const input = fileInput.current;
    if (!input) return;
    input.multiple = !("replace" in target);
    input.click();
  }

  /** Drag-and-drop handlers for one area; `key` tells the areas apart for the highlight. */
  function dropZone(key: string, onFiles: (files: FileList) => void) {
    return {
      onDragOver: (event: DragEvent) => {
        event.preventDefault();
        if (dragTarget !== key) setDragTarget(key);
      },
      onDragLeave: (event: DragEvent<HTMLElement>) => {
        if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragTarget(null);
      },
      onDrop: (event: DragEvent) => {
        event.preventDefault();
        setDragTarget(null);
        if (event.dataTransfer.files.length) onFiles(event.dataTransfer.files);
      },
    };
  }

  async function updateUpload(id: string, patch: Partial<Upload>) {
    if (!(await allowDocumentChange())) return;
    setUploads((current) =>
      current.map((item) => (item.id === id ? { ...item, ...patch } : item)),
    );
    setRowErrors((current) => ({ ...current, [id]: [] }));
  }

  async function removeUpload(upload: Upload) {
    if (!(await allowDocumentChange())) return;
    session.releaseUrl(upload.url);
    setUploads((current) => current.filter((item) => item.id !== upload.id));
    setLeadingGap(false);
    setError(null);
  }

  function validate() {
    const rows: RowErrors = {};
    const form: string[] = [];
    if (uploads.length < MIN_FILES) form.push(t.upload.errors.needTwo);
    for (const upload of uploads) {
      const messages: string[] = [];
      if (!upload.title.trim()) messages.push(t.upload.errors.needName);
      if (upload.date && !validDate(upload.date)) messages.push(t.upload.errors.badDate);
      if (messages.length) rows[upload.id] = messages;
    }
    setRowErrors(rows);
    setFormErrors(form);
    const firstRow = uploads.find((upload) => rows[upload.id]?.length);
    if (firstRow) {
      document.getElementById(`name-${firstRow.id}`)?.focus();
    } else if (form.length) {
      formSummaryRef.current?.focus();
    }
    return !form.length && !firstRow;
  }

  async function compare() {
    setNotices([]);
    setError(null);
    if (!validate()) return;
    // Comparing again replaces the current review; ask first if work would be lost.
    if (!(await allowDocumentChange())) return;
    if (!comparisonService.configured) {
      setError(new ComparisonError("not-configured"));
      return;
    }
    const controller = new AbortController();
    abort.current = controller;
    setBusy("compare");
    try {
      const result = await comparisonService.compare(uploads, controller.signal);
      if (controller.signal.aborted) return;
      session.openReview(result);
      router.push("/analysis");
    } catch (reason) {
      if (controller.signal.aborted || isAbort(reason)) return;
      const failure =
        reason instanceof ComparisonError
          ? reason
          : new ComparisonError("server", { detail: String(reason) });
      setError(failure);
      if (failure.fileName) {
        const row = uploads.find((upload) => upload.filename === failure.fileName);
        if (row)
          setRowErrors((current) => ({
            ...current,
            [row.id]: [t.errors.kinds[failure.kind] ?? t.errors.kinds.server],
          }));
      }
      if (failure.kind === "ocr-unavailable" || failure.kind === "unreachable") recheck();
    } finally {
      if (abort.current === controller) {
        abort.current = null;
        setBusy(null);
      }
    }
  }

  function cancelCompare() {
    abort.current?.abort();
    abort.current = null;
    setBusy(null);
  }

  async function openExample(id: string | "offline") {
    const hasWork = uploads.length > 0 || work.any;
    if (
      hasWork &&
      !(await confirm({
        title: t.confirm.replaceTitle,
        body: t.confirm.replaceBody,
        confirmLabel: t.confirm.replaceConfirm,
        cancelLabel: t.confirm.replaceKeep,
      }))
    )
      return;
    setError(null);
    if (id === "offline") {
      session.clearAll();
      session.openReview(offlineExampleService.get());
      router.push("/analysis");
      return;
    }
    const controller = new AbortController();
    abort.current = controller;
    setBusy(id);
    try {
      const result = await comparisonService.getExample(id, controller.signal);
      session.clearAll();
      session.openReview(result);
      router.push("/analysis");
    } catch (reason) {
      if (!isAbort(reason))
        setError(
          reason instanceof ComparisonError
            ? reason
            : new ComparisonError("server", { detail: String(reason) }),
        );
    } finally {
      if (abort.current === controller) abort.current = null;
      setBusy(null);
    }
  }

  if (busy === "compare") {
    return (
      <main id="main" className="start-main">
        <section className="comparing" aria-live="polite">
          <p className="step-label">{t.start.stepLabel(1, 2)}</p>
          <h1 ref={comparingRef} tabIndex={-1}>
            {t.comparing.heading}
          </h1>
          <LoaderCircle className="spinner" size={40} aria-hidden="true" />
          <ol className="comparing-steps">
            {t.comparing.steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
          <p>{t.comparing.note}</p>
          <button type="button" className="button button-secondary" onClick={cancelCompare}>
            {t.comparing.cancel}
          </button>
        </section>
      </main>
    );
  }

  const canCompare = health.state !== "not-configured";
  // On-screen order: a record or an empty slot. A leading gap keeps a lone second record on the right.
  const gap = leadingGap && uploads.length === 1;
  const slots: (Upload | null)[] = gap ? [null, ...uploads] : [...uploads];
  while (slots.length < MIN_FILES) slots.push(null);
  const ready = uploads.length >= MIN_FILES;
  return (
    <main id="main" className="compare-main">
      <input
        ref={fileInput}
        type="file"
        multiple
        accept={ACCEPT_ATTRIBUTE}
        className="visually-hidden"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(event) => {
          const files = event.target.files;
          const target = pickTarget.current;
          if (files?.length) {
            if ("replace" in target) void replaceFile(target.replace, files);
            else void addFiles(files, target);
          }
          event.target.value = "";
        }}
      />

      <header className="compare-intro">
        <ol className="stepper" aria-label={t.start.stepLabel(1, 2)}>
          <li aria-current="step">
            <span aria-hidden="true">1</span> {t.start.stepAdd}
          </li>
          <li>
            <span aria-hidden="true">2</span> {t.start.stepReview}
          </li>
        </ol>
        <div className="compare-heading">
          <h1 id="add-heading" tabIndex={-1}>
            {t.start.title}
          </h1>
          {review && (
            <p className="review-open" role="status">
              <span>
                {review.kind === "example" ? `${t.examples.madeUp}:` : t.start.reviewOpen}{" "}
                <span className="review-open-title">
                  {review.caseTitle ?? review.documents[0]?.title}
                </span>
              </span>
              <Link className="text-link" href="/analysis">
                {t.start.backToReview}
                <ArrowRight size={16} aria-hidden="true" />
              </Link>
            </p>
          )}
        </div>
        <p className="lead">{t.start.lead}</p>
        <ServiceNotice health={health} />
      </header>

      <section aria-labelledby="add-heading">
        <ol className="document-list" aria-label={t.upload.heading}>
          {slots.map((upload, position) => {
            if (upload) {
              return (
                <DocumentRow
                  key={upload.id}
                  upload={upload}
                  position={position}
                  errors={rowErrors[upload.id] ?? []}
                  dragging={dragTarget === upload.id}
                  dropProps={dropZone(upload.id, (files) => void replaceFile(upload, files))}
                  previewFailed={noPreview.has(upload.id)}
                  onPreviewError={() =>
                    setNoPreview((current) => new Set(current).add(upload.id))
                  }
                  onChange={(patch) => void updateUpload(upload.id, patch)}
                  onReplace={() => choose({ replace: upload })}
                  onRemove={() => void removeUpload(upload)}
                />
              );
            }
            const target = { at: gap ? 0 : uploads.length, slot: position };
            const key = `slot-${position}`;
            return (
              <li key={key} className="document-slot">
                <button
                  type="button"
                  className={`drop-area${dragTarget === key ? " is-dragging" : ""}`}
                  onClick={() => choose(target)}
                  {...dropZone(key, (files) => void addFiles(files, target))}
                >
                  <span className="slot-number" aria-hidden="true">
                    {position + 1}
                  </span>
                  <span className="row-label">{t.start.rowLabel(position + 1)}</span>
                  <span className="slot-hint">{t.start.slotHint(position + 1)}</span>
                  <span className="slot-action">
                    <span className="slot-choose">
                      <Plus size={18} aria-hidden="true" /> {t.start.choose}
                    </span>
                    <span className="slot-or">{t.start.dropHere}</span>
                  </span>
                </button>
              </li>
            );
          })}
          {ready && uploads.length < MAX_FILES && (
            <li className="document-slot is-more">
              <button
                type="button"
                className={`drop-area${dragTarget === "more" ? " is-dragging" : ""}`}
                onClick={() => choose({ at: uploads.length, slot: uploads.length })}
                {...dropZone("more", (files) => void addFiles(files))}
              >
                <Plus size={18} aria-hidden="true" />
                <span className="row-label">{t.upload.addAnother}</span>
                <span className="slot-or">{t.start.addAnotherHint}</span>
              </button>
            </li>
          )}
        </ol>

        {notices.length > 0 && (
          <div className="callout callout-warning" role="alert">
            <CircleAlert size={22} aria-hidden="true" />
            <ul>
              {notices.map((message) => (
                <li key={message}>{message}</li>
              ))}
            </ul>
          </div>
        )}

        {formErrors.length > 0 && (
          <div
            className="callout callout-error"
            role="alert"
            tabIndex={-1}
            ref={formSummaryRef}
          >
            <CircleAlert size={22} aria-hidden="true" />
            <ul>
              {formErrors.map((message) => (
                <li key={message}>{message}</li>
              ))}
            </ul>
          </div>
        )}

        {error && (
          <ErrorPanel
            ref={errorRef}
            error={error}
            onRetry={canCompare && error.kind !== "not-found" ? compare : undefined}
            onBack={() => {
              setError(null);
              document.getElementById("add-heading")?.focus();
            }}
            onExample={() => void openExample("offline")}
          />
        )}

        <div className="compare-bar">
          <div className="compare-status">
            <p role="status" className={`compare-count${ready ? " is-ready" : ""}`}>
              {ready && <Check size={18} aria-hidden="true" />}
              {t.upload.count(uploads.length)}
            </p>
            <p className="compare-rules">
              {t.upload.rules(MAX_FILES, MAX_MB)} {t.start.selectionHint}
            </p>
            <p className="send-notice">
              <ShieldCheck size={16} aria-hidden="true" /> {t.upload.sendNotice}
            </p>
          </div>
          <button
            type="button"
            className="button button-primary button-large"
            onClick={() => void compare()}
            disabled={busy !== null}
          >
            {t.upload.compare} <ArrowRight size={22} aria-hidden="true" />
          </button>
        </div>
      </section>

      <section className="example-strip" aria-labelledby="examples-heading">
        <div className="example-strip-head">
          <h2 id="examples-heading">{t.examples.heading}</h2>
          <p>{t.start.examplesLead}</p>
        </div>
        <ul className="example-list">
          {examples.map((example) => (
            <li key={example.id}>
              <button
                type="button"
                className="example-button"
                onClick={() => void openExample(example.id)}
                disabled={busy !== null}
              >
                <strong>{example.title}</strong>
                <span>
                  {busy === example.id
                    ? t.examples.loading
                    : t.examples.documents(example.documentCount)}
                </span>
              </button>
            </li>
          ))}
          <li>
            <button
              type="button"
              className="example-button"
              onClick={() => void openExample("offline")}
              disabled={busy !== null}
            >
              <strong>{t.examples.offlineTitle}</strong>
              <span>{t.examples.documents(2)}</span>
            </button>
          </li>
        </ul>
      </section>

      <footer className="compare-foot">
        <p>{t.start.notVerdict}</p>
        {IS_MOCK && <PrototypeControls />}
        <p className="version">{t.version}</p>
      </footer>
    </main>
  );
}

/** Clearly labeled reviewer controls; only rendered with the mock data source. */
function PrototypeControls() {
  const scenario = useSyncExternalStore(
    mockScenario.subscribe,
    mockScenario.get,
    mockScenario.get,
  );
  return (
    <details className="disclosure prototype-controls">
      <summary>
        <span>{t.prototype.controlsHeading}</span>
      </summary>
      <p className="muted">{t.prototype.controlsHelp}</p>
      <label htmlFor="mock-scenario">{t.prototype.scenarioLabel}</label>
      <select
        id="mock-scenario"
        value={scenario}
        onChange={(event) => mockScenario.set(event.target.value as MockScenario)}
      >
        {MOCK_SCENARIOS.map((value) => (
          <option key={value} value={value}>
            {t.prototype.scenarios[value]}
          </option>
        ))}
      </select>
    </details>
  );
}

function ServiceNotice({ health }: { health: Health }) {
  const message =
    health.state === "checking"
      ? t.service.checking
      : health.state === "not-configured"
        ? t.service.notConfigured
        : health.state === "unreachable"
          ? t.service.unreachable
          : health.state === "no-ocr"
            ? t.service.cannotReadScans
            : null;
  if (!message) return null;
  return (
    <div
      className={`callout ${health.state === "checking" ? "callout-info" : "callout-warning"}`}
      role="status"
    >
      {health.state === "checking" ? (
        <LoaderCircle className="spinner" size={22} aria-hidden="true" />
      ) : (
        <Info size={22} aria-hidden="true" />
      )}
      <p>{message}</p>
    </div>
  );
}

function DocumentRow({
  upload,
  position,
  errors,
  dragging,
  dropProps,
  previewFailed,
  onPreviewError,
  onChange,
  onReplace,
  onRemove,
}: {
  upload: Upload;
  position: number;
  errors: string[];
  dragging: boolean;
  dropProps: Pick<
    HTMLAttributes<HTMLLIElement>,
    "onDragOver" | "onDragLeave" | "onDrop"
  >;
  previewFailed: boolean;
  onPreviewError: () => void;
  onChange: (patch: Partial<Upload>) => void;
  onReplace: () => void;
  onRemove: () => void;
}) {
  const id = useId();
  const errorId = `${id}-errors`;
  const label = upload.title || upload.filename;
  return (
    <li
      className={`document-row${errors.length ? " has-error" : ""}${dragging ? " is-dragging" : ""}`}
      {...dropProps}
    >
      <div className="document-row-head">
        <span className="document-number" aria-hidden="true">
          {position + 1}
        </span>
        <div className="document-row-title">
          <p className="row-label">{t.start.rowLabel(position + 1)}</p>
          <p className="file-name" translate="no">
            {upload.filename}
          </p>
        </div>
        <div className="document-row-actions">
          <button
            type="button"
            className="button button-quiet"
            onClick={onReplace}
            aria-label={t.start.replaceLabel(label)}
          >
            <RefreshCw size={18} aria-hidden="true" /> {t.start.replace}
          </button>
          <button
            type="button"
            className="button button-quiet"
            onClick={onRemove}
            aria-label={t.upload.remove(label)}
          >
            <Trash2 size={18} aria-hidden="true" /> {t.upload.removeLabel}
          </button>
        </div>
      </div>
      <div className="document-row-body">
        <div className="document-thumb">
          {previewFailed ? (
            <div className="thumb-placeholder">
              <FileImage size={32} aria-hidden="true" />
              <span>{t.upload.previewUnavailable}</span>
            </div>
          ) : (
            <img
              src={upload.url}
              alt={t.upload.thumbnailAlt(label)}
              width={180}
              height={240}
              onError={onPreviewError}
            />
          )}
        </div>
        <div className="document-fields">
          <label htmlFor={`name-${upload.id}`}>{t.upload.nameLabel}</label>
          <input
            id={`name-${upload.id}`}
            name={`name-${upload.id}`}
            autoComplete="off"
            value={upload.title}
            placeholder={t.upload.namePlaceholder}
            aria-invalid={errors.length > 0}
            aria-describedby={errors.length ? errorId : undefined}
            onChange={(event) => onChange({ title: event.target.value })}
          />
          <label htmlFor={`date-${upload.id}`}>
            {t.upload.dateLabel} <span className="muted">({t.start.optional})</span>
          </label>
          <input
            id={`date-${upload.id}`}
            name={`date-${upload.id}`}
            type="date"
            autoComplete="off"
            value={upload.date}
            aria-describedby={`date-hint-${upload.id}`}
            onChange={(event) => onChange({ date: event.target.value })}
          />
          <span id={`date-hint-${upload.id}`} className="visually-hidden">
            {t.upload.dateHint}
          </span>
          <details className="disclosure">
            <summary>{t.upload.moreAboutDocument}</summary>
            <label htmlFor={`kind-${upload.id}`}>{t.upload.kindLabel}</label>
            <select
              id={`kind-${upload.id}`}
              name={`kind-${upload.id}`}
              value={upload.docType}
              onChange={(event) => onChange({ docType: event.target.value as DocType })}
            >
              {DOC_TYPES.map((type) => (
                <option key={type} value={type}>
                  {t.upload.kinds[type]}
                </option>
              ))}
            </select>
          </details>
          {errors.length > 0 && (
            <ul id={errorId} className="field-errors">
              {errors.map((message) => (
                <li key={message}>
                  <CircleAlert size={18} aria-hidden="true" /> {message}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </li>
  );
}

